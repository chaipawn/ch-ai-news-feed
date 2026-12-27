from collections.abc import Awaitable, Callable
from zoneinfo import ZoneInfo

from news_feed.crawler.feeds import read_feed
from news_feed.crawler.fetching import FetchedResponse
from news_feed.crawler.models import ArticleLink
from news_feed.crawler.sitemaps import list_sitemap, parse_sitemap


async def read_published_list(
    response: FetchedResponse,
    timezone: ZoneInfo,
    fetch: Callable[[str], Awaitable[FetchedResponse]],
) -> list[ArticleLink]:
    """Read a feed or sitemap, told apart by content."""
    sitemap = parse_sitemap(response)
    if sitemap is None:
        return read_feed(response)
    return await list_sitemap(sitemap, timezone, fetch)
