import html
from collections.abc import Iterable, Iterator
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup, NavigableString, Tag

from news_feed.crawler.dates import parse_article_time
from news_feed.crawler.decoding import decode_page
from news_feed.crawler.excerpts import shorten
from news_feed.crawler.models import (
    ArticlePage,
    CrawlError,
    Extracted,
    ExtractedArticle,
    FailureKind,
    FieldSource,
)
from news_feed.crawler.page_metadata import (
    find_article,
    read_json_ld,
    read_meta_tags,
    to_raw_metadata,
)
from news_feed.crawler.rules import SourceRules

MIN_PARAGRAPH_CHARACTERS = 40
LINE_BREAKING_TAGS = {"br", "div", "li", "p"}
NON_ARTICLE_TAGS = frozenset({"aside", "figure", "footer", "form", "header", "nav"})


def extract_article(page: ArticlePage, rules: SourceRules) -> ExtractedArticle:
    document = BeautifulSoup(decode_page(page.content, page.charset), "lxml")
    json_ld_blocks = read_json_ld(document)
    json_ld = find_article(json_ld_blocks)
    meta = read_meta_tags(document)
    timezone = ZoneInfo(rules.timezone)

    def from_json_ld(*names: str) -> Iterator[tuple[FieldSource, list[str]]]:
        return ((FieldSource.JSON_LD, _texts(json_ld.get(name))) for name in names)

    def from_meta(*names: str) -> Iterator[tuple[FieldSource, list[str]]]:
        return ((FieldSource.META, _texts(meta.get(name))) for name in names)

    def from_page(name: str) -> tuple[FieldSource, Iterator[str]]:
        return FieldSource.PAGE, (_visible_text(tag) for tag in _outermost(document, name))

    title = _first_usable(
        (source, _first(values))
        for source, values in (
            *from_json_ld("headline", "name"),
            *from_meta("og:title", "twitter:title"),
            from_page("h1"),
            from_page("title"),
        )
    )
    if title is None:
        raise CrawlError(FailureKind.MISSING_TITLE, "The page has no title")

    return ExtractedArticle(
        url=page.link.url,
        canonical_url=_first_usable(
            [(FieldSource.PAGE, _canonical_url(document, httpx.URL(page.url)))]
        ),
        title=title,
        excerpt=_first_usable(
            (source, _first(shorten(_without_markup(value)) for value in values))
            for source, values in (
                *from_json_ld("description"),
                *from_meta("og:description", "description", "twitter:description"),
                (FieldSource.PAGE, _real_paragraphs(document)),
            )
        ),
        published_at=_first_usable(
            (source, _first(parse_article_time(value, timezone) for value in values))
            for source, values in (
                *from_json_ld("datePublished"),
                *from_meta("article:published_time", "date", "pubdate"),
            )
        ),
        updated_at=_first_usable(
            (source, _first(parse_article_time(value, timezone) for value in values))
            for source, values in (
                *from_json_ld("dateModified"),
                *from_meta("article:modified_time", "og:updated_time"),
            )
        ),
        author=_first_usable(
            (source, ", ".join(value for value in values if not _is_web_link(value)))
            for source, values in (
                *from_json_ld("author"),
                *from_meta("article:author", "author"),
            )
        ),
        section=_first_usable(
            (source, _first(values))
            for source, values in (
                *from_json_ld("articleSection"),
                *from_meta("article:section"),
            )
        ),
        tags=_first_usable(
            (source, _split_tags(values))
            for source, values in (
                *from_json_ld("keywords"),
                *from_meta("article:tag", "news_keywords", "keywords"),
            )
        ),
        image_url=_first_usable(
            (source, _first(_absolute_url(page.url, value) for value in values))
            for source, values in (
                (FieldSource.JSON_LD, _texts(json_ld.get("image"), key="url")),
                *from_meta("og:image", "twitter:image"),
            )
        ),
        raw_metadata=to_raw_metadata(json_ld_blocks, meta),
    )


def _first_usable[T](
    candidates: Iterable[tuple[FieldSource, T | None]],
) -> Extracted[T] | None:
    for source, value in candidates:
        if value:
            return Extracted(value, source)
    return None


def _first[T](values: Iterable[T | None]) -> T | None:
    return next((value for value in values if value), None)


def _texts(value: object, key: str = "name") -> list[str]:
    """Read text given directly, as an object with the text under `key`, or as a list of either."""
    items = value if isinstance(value, list) else [value]
    texts = [item.get(key) if isinstance(item, dict) else item for item in items]
    cleaned = [_clean(html.unescape(text)) for text in texts if isinstance(text, str)]
    return [text for text in cleaned if text]


def _clean(text: str) -> str:
    return " ".join(text.encode(errors="replace").decode().split())


def _visible_text(tag: Tag) -> str:
    parts = []
    for node in tag.descendants:
        if type(node) is NavigableString:
            parts.append(node)
        elif isinstance(node, Tag) and node.name in LINE_BREAKING_TAGS:
            parts.append(" ")
    return _clean("".join(parts))


def _without_markup(text: str) -> str:
    return _visible_text(BeautifulSoup(text, "lxml")) if "<" in text else text


def _outermost(
    document: BeautifulSoup, name: str, skipping: frozenset[str] = frozenset()
) -> Iterator[Tag]:
    remaining: list[Tag] = [document]
    while remaining:
        tag = remaining.pop()
        if tag.name == name:
            yield tag
        elif tag.name not in skipping:
            remaining.extend(child for child in reversed(tag.contents) if isinstance(child, Tag))


def _real_paragraphs(document: BeautifulSoup) -> Iterator[str]:
    paragraphs = _outermost(document, "p", skipping=NON_ARTICLE_TAGS)
    texts = (_visible_text(paragraph) for paragraph in paragraphs)
    return (text for text in texts if len(text) >= MIN_PARAGRAPH_CHARACTERS)


def _split_tags(values: list[str]) -> tuple[str, ...]:
    tags = (tag.strip() for value in values for tag in value.split(","))
    return tuple(dict.fromkeys(tag for tag in tags if tag))


def _canonical_url(document: BeautifulSoup, page_url: httpx.URL) -> str | None:
    link = document.select_one('link[rel~="canonical" i][href]')
    url = _absolute_url(str(page_url), _clean(str(link["href"]))) if link else None
    return url if url and _site(httpx.URL(url)) == _site(page_url) else None


def _site(url: httpx.URL) -> str:
    return url.host.removeprefix("www.")


def _absolute_url(base: str, value: str) -> str | None:
    if not value:
        return None
    try:
        url = httpx.URL(base).join(value)
        return str(url) if _is_web_link(str(url)) and url.host else None
    except httpx.InvalidURL, UnicodeError:
        return None


def _is_web_link(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))
