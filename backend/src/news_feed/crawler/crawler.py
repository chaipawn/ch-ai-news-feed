from zoneinfo import ZoneInfo

from news_feed.crawler.discovery import discover_candidates
from news_feed.crawler.extraction import extract_article
from news_feed.crawler.fetching import FetchedResponse, Fetcher, FetchSession
from news_feed.crawler.listing_page import read_listing_page
from news_feed.crawler.models import (
    ArticleLink,
    ArticlePage,
    Candidate,
    CrawlError,
    ExtractedArticle,
    FailureKind,
)
from news_feed.crawler.outside_world import Clock, Network, SystemClock, SystemNetwork
from news_feed.crawler.published_lists import read_published_list
from news_feed.crawler.rules import InvalidRuleError, SourceRules


class Crawler:
    def __init__(self, network: Network | None = None, clock: Clock | None = None) -> None:
        self._fetcher = Fetcher(network or SystemNetwork(), clock or SystemClock())

    async def discover(self, url: str) -> list[Candidate]:
        return await discover_candidates(
            url, FetchSession(self._fetcher), self._fetcher.sitemaps_in_robots_txt
        )

    async def list_articles(self, candidate: Candidate, rules: SourceRules) -> list[ArticleLink]:
        if candidate.is_listing_page:
            if rules.article_links is None:
                raise InvalidRuleError("A listing page needs an article_links rule")
            return read_listing_page(await self._fetch_web_page(candidate.url), rules.article_links)
        session = FetchSession(self._fetcher)
        response = await session.fetch(candidate.url)
        return await read_published_list(response, ZoneInfo(rules.timezone), session.fetch)

    async def fetch_article(self, link: ArticleLink) -> ArticlePage:
        response = await self._fetch_web_page(link.url)
        return ArticlePage(
            link=link,
            url=str(response.url),
            content=response.content,
            charset=response.charset,
        )

    def extract(self, page: ArticlePage, rules: SourceRules) -> ExtractedArticle:
        return extract_article(page, rules)

    async def _fetch_web_page(self, url: str) -> FetchedResponse:
        response = await self._fetcher.fetch(url)
        if not response.is_web_page:
            raise CrawlError(
                FailureKind.NOT_PARSEABLE, f"Expected a web page, got {response.media_type}"
            )
        return response
