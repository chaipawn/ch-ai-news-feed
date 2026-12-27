from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
from lxml import etree  # ty: ignore[missing-module-member]

from news_feed.crawler.bodies import is_gzip, unpack_gzip
from news_feed.crawler.dates import parse_article_time
from news_feed.crawler.decoding import decode_page
from news_feed.crawler.fetching import FetchedResponse
from news_feed.crawler.models import (
    ArticleLink,
    CrawlError,
    Extracted,
    FailureKind,
    FieldSource,
)
from news_feed.crawler.pacing import MAX_WAIT_SECONDS
from news_feed.crawler.plain_text import clean, without_markup
from news_feed.crawler.rules import BuiltInField
from news_feed.crawler.web_links import absolute_url

MAX_CHILD_SITEMAPS = 5
BEFORE_ANY_DATE = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Sitemap:
    url: str
    root: etree._Element


def parse_sitemap(response: FetchedResponse) -> Sitemap | None:
    """Return nothing when the response is something else, such as a feed."""
    content = unpack_gzip(response.content) if is_gzip(response.content) else response.content
    parser = etree.XMLParser(
        encoding="utf-8", resolve_entities=False, no_network=True, remove_comments=True
    )
    try:
        root = etree.fromstring(decode_page(content, response.charset).strip().encode(), parser)
    except etree.XMLSyntaxError:
        return None
    is_sitemap = etree.QName(root).localname in {"urlset", "sitemapindex"}
    return Sitemap(str(response.url), root) if is_sitemap else None


async def list_sitemap(
    sitemap: Sitemap, timezone: ZoneInfo, fetch: Callable[[str], Awaitable[FetchedResponse]]
) -> list[ArticleLink]:
    """Read the sitemap, or the newest sitemaps it lists. Fail only if that finds no article."""
    links = _article_links(sitemap)
    failures: list[CrawlError] = []
    for url in _newest_children(sitemap, timezone):
        try:
            child = parse_sitemap(await fetch(url))
            if child is None:
                raise CrawlError(FailureKind.NOT_PARSEABLE, f"Expected a sitemap at {url}")
        except CrawlError as failure:
            failures.append(failure)
            if (failure.retry_after_seconds or 0) > MAX_WAIT_SECONDS:
                break
        else:
            for link in _article_links(child).values():
                links.setdefault(link.url, link)
    if failures and not links:
        raise failures[0]
    return list(links.values())


def _newest_children(sitemap: Sitemap, timezone: ZoneInfo) -> list[str]:
    modified_at: dict[str, datetime] = {}
    for entry in sitemap.root.iterfind("{*}sitemap"):
        url = absolute_url(sitemap.url, _text(entry, "loc"))
        if url:
            modified = parse_article_time(_text(entry, "lastmod"), timezone)
            modified_at.setdefault(url, modified.at if modified else BEFORE_ANY_DATE)
    newest_first = sorted(
        modified_at, key=lambda url: (modified_at[url], _is_named_news(url)), reverse=True
    )
    return newest_first[:MAX_CHILD_SITEMAPS]


def _is_named_news(url: str) -> bool:
    return "news" in httpx.URL(url).path.lower()


def _article_links(sitemap: Sitemap) -> dict[str, ArticleLink]:
    links: dict[str, ArticleLink] = {}
    for entry in sitemap.root.iterfind("{*}url"):
        url = absolute_url(sitemap.url, _text(entry, "loc"))
        if url and entry.find("{*}news") is not None:
            links.setdefault(url, ArticleLink(url, dict(_metadata(entry, sitemap.url))))
    return links


def _metadata(
    entry: etree._Element, sitemap_url: str
) -> Iterator[tuple[BuiltInField, Extracted[tuple[str, ...]]]]:
    values = {
        BuiltInField.TITLE: without_markup(_text(entry, "news/{*}title")),
        BuiltInField.PUBLISHED_AT: _text(entry, "news/{*}publication_date"),
        BuiltInField.UPDATED_AT: _text(entry, "lastmod"),
        BuiltInField.TAGS: without_markup(_text(entry, "news/{*}keywords")),
        BuiltInField.IMAGE_URL: absolute_url(sitemap_url, _text(entry, "image/{*}loc")),
    }
    for field, value in values.items():
        if value:
            yield field, Extracted((value,), FieldSource.SITEMAP)


def _text(entry: etree._Element, path: str) -> str:
    return clean(entry.findtext(f"{{*}}{path}") or "")
