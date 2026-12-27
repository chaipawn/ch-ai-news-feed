from collections.abc import Awaitable, Callable
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from news_feed.crawler.decoding import decode_page
from news_feed.crawler.fetching import FetchedResponse
from news_feed.crawler.models import Candidate, CrawlError
from news_feed.crawler.pacing import MAX_WAIT_SECONDS
from news_feed.crawler.plain_text import clean
from news_feed.crawler.published_lists import read_published_list
from news_feed.crawler.rules import SourceRules
from news_feed.crawler.web_links import absolute_url, base_address

type Fetch = Callable[[str], Awaitable[FetchedResponse]]

ADVERTISED_FEEDS = ", ".join(
    f'link[rel~="alternate" i][type^="{media_type}" i][href]'
    for media_type in ("application/rss+xml", "application/atom+xml")
)
COMMON_FEED_PATHS = ("/feed", "/rss", "/rss.xml", "/feed.xml", "/atom.xml", "/index.xml")
COMMON_SITEMAP_PATHS = ("/sitemap.xml", "/news-sitemap.xml")
MAX_ADVERTISED_FEEDS = 10
MAX_LISTED_SITEMAPS = 10


async def discover_candidates(
    url: str, fetch: Fetch, sitemaps_in_robots_txt: Callable[[httpx.URL], Awaitable[list[str]]]
) -> list[Candidate]:
    given = await fetch(url)
    search = _Search(fetch)
    given_is_candidate = await search.check(given)
    advertised_feeds = [] if given_is_candidate else _advertised_feeds(given)
    listed_sitemaps = await sitemaps_in_robots_txt(given.url)
    addresses = [
        *advertised_feeds[:MAX_ADVERTISED_FEEDS],
        *(str(given.url.join(path)) for path in COMMON_FEED_PATHS),
        *listed_sitemaps[:MAX_LISTED_SITEMAPS],
        *(str(given.url.join(path)) for path in COMMON_SITEMAP_PATHS),
    ]
    for address in dict.fromkeys(addresses):
        await search.try_address(address)
    return search.result()


class _Search:
    """Checks addresses one by one, and leaves a host alone once it asks for a long wait."""

    def __init__(self, fetch: Fetch) -> None:
        self._fetch = fetch
        self._is_candidate: dict[str, bool] = {}
        self._long_waits: dict[str, CrawlError] = {}

    async def try_address(self, address: str) -> None:
        if address in self._is_candidate:
            return
        try:
            response = await self._fetch_unless_told_to_wait(address)
        except CrawlError:
            return
        if str(response.url) not in self._is_candidate:
            await self.check(response)

    async def check(self, response: FetchedResponse) -> bool:
        lists_articles = await self._lists_articles(response)
        self._is_candidate[str(response.url)] = lists_articles
        return lists_articles

    def result(self) -> list[Candidate]:
        """Fail if nothing was found but a host asked for a wait, as it may still offer a feed."""
        found = [Candidate(url) for url, is_candidate in self._is_candidate.items() if is_candidate]
        if self._long_waits and not found:
            raise next(iter(self._long_waits.values()))
        return found

    async def _lists_articles(self, response: FetchedResponse) -> bool:
        timezone = ZoneInfo(SourceRules().timezone)
        try:
            return bool(
                await read_published_list(response, timezone, self._fetch_unless_told_to_wait)
            )
        except CrawlError:
            return False

    async def _fetch_unless_told_to_wait(self, address: str) -> FetchedResponse:
        host = httpx.URL(address).host
        if host in self._long_waits:
            raise self._long_waits[host].copy()
        try:
            return await self._fetch(address)
        except CrawlError as failure:
            if (failure.retry_after_seconds or 0) > MAX_WAIT_SECONDS:
                self._long_waits[host] = failure
            raise


def _advertised_feeds(page: FetchedResponse) -> list[str]:
    if not page.is_web_page:
        return []
    document = BeautifulSoup(decode_page(page.content, page.charset), "lxml")
    base = base_address(document, str(page.url))
    links = (
        absolute_url(base, clean(str(tag["href"]))) for tag in document.select(ADVERTISED_FEEDS)
    )
    return list(dict.fromkeys(filter(None, links)))
