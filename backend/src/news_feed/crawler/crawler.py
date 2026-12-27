from zoneinfo import ZoneInfo

from news_feed.crawler.extraction import extract_article
from news_feed.crawler.feeds import read_feed
from news_feed.crawler.fetching import FetchedResponse, Fetcher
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
from news_feed.crawler.rules import InvalidRuleError, SourceRules
from news_feed.crawler.sitemaps import list_sitemap, parse_sitemap

READABLE_PAGE_TYPES = {None, "text/html", "application/xhtml+xml"}


class Crawler:
    def __init__(self, network: Network | None = None, clock: Clock | None = None) -> None:
        self._fetcher = Fetcher(network or SystemNetwork(), clock or SystemClock())

    async def list_articles(self, candidate: Candidate, rules: SourceRules) -> list[ArticleLink]:
        if candidate.is_listing_page:
            if rules.article_links is None:
                raise InvalidRuleError("A listing page needs an article_links rule")
            return read_listing_page(await self._fetch_web_page(candidate.url), rules.article_links)
        response = await self._fetcher.fetch(candidate.url)
        sitemap = parse_sitemap(response)
        if sitemap is None:
            return read_feed(response)
        return await list_sitemap(sitemap, ZoneInfo(rules.timezone), self._fetcher.fetch)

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
        if response.media_type not in READABLE_PAGE_TYPES:
            raise CrawlError(
                FailureKind.NOT_PARSEABLE, f"Expected a web page, got {response.media_type}"
            )
        return response
