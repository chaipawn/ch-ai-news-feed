from collections import defaultdict

from bs4 import BeautifulSoup, Tag

from news_feed.crawler.decoding import decode_page
from news_feed.crawler.fetching import FetchedResponse
from news_feed.crawler.models import ArticleLink, CrawlError, FailureKind
from news_feed.crawler.plain_text import clean
from news_feed.crawler.rules import FieldRule
from news_feed.crawler.web_links import absolute_url


def read_listing_page(response: FetchedResponse, rule: FieldRule) -> list[ArticleLink]:
    """Skip an element that links to several pages, as any of them could be the wrong one."""
    document = BeautifulSoup(decode_page(response.content, response.charset), "lxml")
    base_url = _base_url(document, str(response.url))
    attribute = rule.attribute or "href"
    urls_inside = _urls_inside_each_tag(document, attribute, base_url)
    urls: dict[str, None] = {}
    for match in document.select(rule.selector):
        found = (
            _urls_of(match, attribute, base_url)
            if match.has_attr(attribute)
            else urls_inside[id(match)]
        )
        if len(found) == 1:
            urls.update(dict.fromkeys(found))
    if not urls:
        raise CrawlError(
            FailureKind.NOT_PARSEABLE, f"The rule {rule.selector!r} found no links on the page"
        )
    return [ArticleLink(url) for url in urls]


def _base_url(document: BeautifulSoup, page_url: str) -> str:
    base = document.select_one("base[href]")
    return (absolute_url(page_url, clean(str(base["href"]))) if base else None) or page_url


def _urls_inside_each_tag(
    document: BeautifulSoup, attribute: str, base_url: str
) -> defaultdict[int, set[str]]:
    """Pass links up from child to parent once, so deep nesting stays fast.

    A tag with several links may be given only some of them, but always more than one.
    """
    urls_inside: defaultdict[int, set[str]] = defaultdict(set)
    for tag in reversed(document.find_all(True)):
        if tag.name == "a":
            urls_inside[id(tag)] |= _urls_of(tag, attribute, base_url)
        if tag.parent and len(urls_inside[id(tag.parent)]) < 2:
            urls_inside[id(tag.parent)] |= urls_inside[id(tag)]
    return urls_inside


def _urls_of(tag: Tag, attribute: str, base_url: str) -> set[str]:
    url = absolute_url(base_url, clean(str(tag.get(attribute, ""))))
    return {url} if url else set()
