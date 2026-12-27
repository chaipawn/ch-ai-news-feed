import html
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace
from itertools import islice
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup, Tag

from news_feed.crawler.dates import parse_article_time
from news_feed.crawler.decoding import decode_page
from news_feed.crawler.excerpts import MAX_EXCERPT_CHARACTERS, shorten
from news_feed.crawler.models import (
    ArticlePage,
    CrawlError,
    Extracted,
    ExtractedArticle,
    FailureKind,
    FieldSource,
    RuleWarning,
)
from news_feed.crawler.page_metadata import (
    find_article,
    read_json_ld,
    read_meta_tags,
    to_raw_metadata,
)
from news_feed.crawler.plain_text import clean, visible_text
from news_feed.crawler.rules import BuiltInField, FieldRule, SourceRules
from news_feed.crawler.web_links import absolute_url, is_web_link

MAX_RULE_VALUE_CHARACTERS = 1000
MAX_RULE_MATCHES = 50
MIN_PARAGRAPH_CHARACTERS = 40
NON_ARTICLE_TAGS = frozenset({"aside", "figure", "footer", "form", "header", "nav"})


def extract_article(page: ArticlePage, rules: SourceRules) -> ExtractedArticle:
    document = BeautifulSoup(decode_page(page.content, page.charset), "lxml")
    json_ld_blocks = read_json_ld(document)
    json_ld = find_article(json_ld_blocks)
    meta = read_meta_tags(document)
    timezone = ZoneInfo(rules.timezone)

    override_values = {
        field: _values_from_rule(document, rule) for field, rule in rules.overrides.items()
    }
    custom_values = {name: _values_from_rule(document, rule) for name, rule in rules.custom.items()}

    def from_rule(field: BuiltInField) -> tuple[FieldSource, list[str]]:
        return FieldSource.RULE, override_values.get(field, [])

    def from_json_ld(*names: str) -> Iterator[tuple[FieldSource, list[str]]]:
        return ((FieldSource.JSON_LD, _texts(json_ld.get(name))) for name in names)

    def from_meta(*names: str) -> Iterator[tuple[FieldSource, list[str]]]:
        return ((FieldSource.META, _texts(meta.get(name))) for name in names)

    def from_listing(field: BuiltInField) -> Iterator[tuple[FieldSource, tuple[str, ...]]]:
        listed = page.link.metadata.get(field)
        if listed:
            yield listed.source, listed.value

    def from_page(name: str) -> tuple[FieldSource, Iterator[str]]:
        return FieldSource.PAGE, (visible_text(tag) for tag in _outermost(document, name))

    title = _first_usable(
        (source, _first(values))
        for source, values in (
            from_rule(BuiltInField.TITLE),
            *from_json_ld("headline", "name"),
            *from_meta("og:title", "twitter:title"),
            *from_listing(BuiltInField.TITLE),
            from_page("h1"),
            from_page("title"),
        )
    )
    if title is None:
        raise CrawlError(FailureKind.MISSING_TITLE, "The page has no title")

    article = ExtractedArticle(
        url=page.link.url,
        canonical_url=_first_usable(
            [(FieldSource.PAGE, _canonical_url(document, httpx.URL(page.url)))]
        ),
        title=title,
        excerpt=_first_usable(
            (
                source,
                _first(
                    shorten(text, MAX_EXCERPT_CHARACTERS)
                    for text in map(_without_markup, values)
                    if text != title.value
                ),
            )
            for source, values in (
                from_rule(BuiltInField.EXCERPT),
                *from_json_ld("description"),
                *from_meta("og:description", "description", "twitter:description"),
                *from_listing(BuiltInField.EXCERPT),
                (FieldSource.PAGE, _real_paragraphs(document)),
            )
        ),
        published_at=_first_usable(
            (source, _first(parse_article_time(value, timezone) for value in values))
            for source, values in (
                from_rule(BuiltInField.PUBLISHED_AT),
                *from_json_ld("datePublished"),
                *from_meta("article:published_time", "date", "pubdate"),
                *from_listing(BuiltInField.PUBLISHED_AT),
            )
        ),
        updated_at=_first_usable(
            (source, _first(parse_article_time(value, timezone) for value in values))
            for source, values in (
                from_rule(BuiltInField.UPDATED_AT),
                *from_json_ld("dateModified"),
                *from_meta("article:modified_time", "og:updated_time"),
                *from_listing(BuiltInField.UPDATED_AT),
            )
        ),
        author=_first_usable(
            (source, ", ".join(value for value in values if not is_web_link(value)))
            for source, values in (
                from_rule(BuiltInField.AUTHOR),
                *from_json_ld("author"),
                *from_meta("article:author", "author"),
                *from_listing(BuiltInField.AUTHOR),
            )
        ),
        section=_first_usable(
            (source, _first(values))
            for source, values in (
                from_rule(BuiltInField.SECTION),
                *from_json_ld("articleSection"),
                *from_meta("article:section"),
                *from_listing(BuiltInField.SECTION),
            )
        ),
        tags=_first_usable(
            (source, _split_tags(values))
            for source, values in (
                from_rule(BuiltInField.TAGS),
                *from_json_ld("keywords"),
                *from_meta("article:tag", "news_keywords", "keywords"),
                *from_listing(BuiltInField.TAGS),
            )
        ),
        image_url=_first_usable(
            (source, _first(absolute_url(page.url, value) for value in values))
            for source, values in (
                from_rule(BuiltInField.IMAGE_URL),
                (FieldSource.JSON_LD, _texts(json_ld.get("image"), key="url")),
                *from_meta("og:image", "twitter:image"),
                *from_listing(BuiltInField.IMAGE_URL),
            )
        ),
        custom={name: tuple(values) for name, values in custom_values.items() if values},
        raw_metadata=to_raw_metadata(json_ld_blocks, meta),
        warnings=(),
    )
    warnings = (
        *_override_warnings(article, override_values),
        *(_found_no_value(name) for name, values in custom_values.items() if not values),
    )
    return replace(article, warnings=warnings)


def _values_from_rule(document: BeautifulSoup, rule: FieldRule) -> list[str]:
    matches = document.select(rule.selector, limit=MAX_RULE_MATCHES)
    texts = (
        visible_text(tag) if rule.attribute is None else _attribute_text(tag, rule.attribute)
        for tag in matches
    )
    values = (shorten(text, MAX_RULE_VALUE_CHARACTERS) for text in texts)
    usable = (value for value in values if value)
    return list(usable if rule.many else islice(usable, 1))


def _attribute_text(tag: Tag, name: str) -> str:
    return clean(" ".join(tag.get_attribute_list(name)))


def _override_warnings(
    article: ExtractedArticle, override_values: Mapping[BuiltInField, list[str]]
) -> Iterator[RuleWarning]:
    for field, values in override_values.items():
        extracted: Extracted[object] | None = getattr(article, field)
        if not values:
            yield _found_no_value(field)
        elif extracted is None or extracted.source != FieldSource.RULE:
            yield RuleWarning(field, f"The rule for '{field}' matched, but its value can't be used")


def _found_no_value(field: str) -> RuleWarning:
    return RuleWarning(field, f"The rule for '{field}' found no value on the page")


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
    cleaned = [clean(html.unescape(text)) for text in texts if isinstance(text, str)]
    return [text for text in cleaned if text]


def _without_markup(text: str) -> str:
    return visible_text(BeautifulSoup(text, "lxml")) if "<" in text else text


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
    texts = (visible_text(paragraph) for paragraph in paragraphs)
    return (text for text in texts if len(text) >= MIN_PARAGRAPH_CHARACTERS)


def _split_tags(values: Iterable[str]) -> tuple[str, ...]:
    tags = (tag.strip() for value in values for tag in value.split(","))
    return tuple(dict.fromkeys(tag for tag in tags if tag))


def _canonical_url(document: BeautifulSoup, page_url: httpx.URL) -> str | None:
    link = document.select_one('link[rel~="canonical" i][href]')
    url = absolute_url(str(page_url), clean(str(link["href"]))) if link else None
    return url if url and _site(httpx.URL(url)) == _site(page_url) else None


def _site(url: httpx.URL) -> str:
    return url.host.removeprefix("www.")
