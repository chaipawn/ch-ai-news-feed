from news_feed.crawler.fetching import Fetcher
from news_feed.crawler.models import ArticleLink, ArticlePage
from news_feed.crawler.outside_world import Clock, Network, SystemClock, SystemNetwork


class Crawler:
    def __init__(self, network: Network | None = None, clock: Clock | None = None) -> None:
        self._clock = clock or SystemClock()
        self._fetcher = Fetcher(network or SystemNetwork())

    async def fetch_article(self, link: ArticleLink) -> ArticlePage:
        response = await self._fetcher.fetch(link.url)
        return ArticlePage(link=link, url=str(response.url), content=response.content)
