import io
import re
from collections.abc import Iterable, Iterator, Mapping

import feedparser
from bs4 import BeautifulSoup

from news_feed.crawler.decoding import decode_page
from news_feed.crawler.excerpts import MAX_EXCERPT_CHARACTERS, shorten
from news_feed.crawler.fetching import FetchedResponse
from news_feed.crawler.models import (
    ArticleLink,
    CrawlError,
    Extracted,
    FailureKind,
    FieldSource,
)
from news_feed.crawler.plain_text import clean, visible_text
from news_feed.crawler.rules import BuiltInField
from news_feed.crawler.web_links import absolute_url

type FeedValues = Mapping[str, object]

WORD_TOO_LONG_FOR_FEEDPARSER = re.compile(r"[\w.+-]{1000,}", re.ASCII)


def read_feed(response: FetchedResponse) -> list[ArticleLink]:
    feed_url = str(response.url)
    links: dict[str, ArticleLink] = {}
    for entry in _parse_entries(decode_page(response.content, response.charset)):
        url = absolute_url(feed_url, _text(entry, "link"))
        if url and url not in links:
            links[url] = ArticleLink(url, _metadata(entry, feed_url))
    return list(links.values())


def _parse_entries(text: str) -> list[FeedValues]:
    """Drop very long words first: feedparser's search for emails takes hours on a hostile one."""
    try:
        feed = feedparser.parse(
            io.BytesIO(WORD_TOO_LONG_FOR_FEEDPARSER.sub("", text).encode()),
            response_headers={"content-type": "application/xml; charset=utf-8"},
            resolve_relative_uris=False,
            sanitize_html=False,
        )
    except Exception as error:
        raise CrawlError(FailureKind.NOT_PARSEABLE, "The feed is damaged") from error
    if not feed.get("version"):
        raise CrawlError(FailureKind.NOT_PARSEABLE, "Expected an RSS or Atom feed")
    return feed.entries


def _metadata(entry: FeedValues, feed_url: str) -> dict[BuiltInField, Extracted[tuple[str, ...]]]:
    values: dict[BuiltInField, Iterable[str | None]] = {
        BuiltInField.TITLE: [_plain_text(_text(entry, "title"))],
        BuiltInField.EXCERPT: [
            shorten(_plain_text(_text(entry, "summary")), MAX_EXCERPT_CHARACTERS)
        ],
        BuiltInField.PUBLISHED_AT: [clean(_text(entry, "published"))],
        BuiltInField.UPDATED_AT: [clean(_text(entry, "updated"))],
        BuiltInField.AUTHOR: _author_names(entry),
        BuiltInField.TAGS: [
            _plain_text(_text(tag, "label") or _text(tag, "term")) for tag in _groups(entry, "tags")
        ],
        BuiltInField.IMAGE_URL: [absolute_url(feed_url, image) for image in _images(entry)],
    }
    usable = {field: tuple(filter(None, found)) for field, found in values.items()}
    return {field: Extracted(found, FieldSource.FEED) for field, found in usable.items() if found}


def _author_names(entry: FeedValues) -> Iterator[str]:
    """Read the last name from the original text, where feedparser can't split it wrongly."""
    for author in _groups(entry, "authors")[:-1]:
        yield _plain_text(_text(author, "name"))
    yield _without_email_address(_plain_text(_text(entry, "author")))


def _without_email_address(author: str) -> str:
    if "@" not in author:
        return author
    return " ".join(word for word in author.split() if "@" not in word).strip("()")


def _images(entry: FeedValues) -> Iterator[str]:
    for media in _groups(entry, "media_content"):
        if _text(media, "medium") == "image" or _is_image_type(media):
            yield _text(media, "url")
    for link in _groups(entry, "links"):
        if _text(link, "rel") == "enclosure" and _is_image_type(link):
            yield _text(link, "href")
    for thumbnail in _groups(entry, "media_thumbnail"):
        yield _text(thumbnail, "url")


def _is_image_type(media: FeedValues) -> bool:
    return _text(media, "type").startswith("image/")


def _groups(values: FeedValues, name: str) -> list[FeedValues]:
    groups = values.get(name)
    return (
        [group for group in groups if isinstance(group, dict)] if isinstance(groups, list) else []
    )


def _text(values: FeedValues, name: str) -> str:
    """Read through a plain dict: feedparser's own answers `published` for a missing `updated`."""
    value = dict(values).get(name)
    return value if isinstance(value, str) else ""


def _plain_text(text: str) -> str:
    has_markup = "<" in text or "&" in text
    return visible_text(BeautifulSoup(text, "lxml")) if has_markup else clean(text)
