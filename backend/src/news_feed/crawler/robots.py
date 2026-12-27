import asyncio
import math
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx
from protego import Protego

from news_feed.crawler.models import CrawlError, FailureKind
from news_feed.crawler.outside_world import Clock
from news_feed.crawler.pacing import MAX_WAIT_SECONDS
from news_feed.crawler.web_links import absolute_url

REUSE_SECONDS = 10 * 60
ALLOW_EVERYTHING = ""


@dataclass
class _Site:
    loading: asyncio.Lock = field(default_factory=asyncio.Lock)
    expires_at: float = -math.inf
    outcome: Protego | CrawlError = field(default_factory=Protego)


class RobotsGate:
    """Decides whether a site's robots.txt lets us request a page, and how slowly."""

    def __init__(
        self, user_agent: str, clock: Clock, read: Callable[[httpx.URL], Awaitable[bytes]]
    ) -> None:
        self._user_agent = user_agent
        self._clock = clock
        self._read = read
        self._sites: defaultdict[httpx.URL, _Site] = defaultdict(_Site)

    async def required_delay(self, url: httpx.URL) -> float:
        rules = await self._rules_for(url.join("/robots.txt"))
        if not rules.can_fetch(str(url), self._user_agent):
            raise CrawlError(
                FailureKind.ROBOTS_DISALLOWED, f"{url.host} does not allow crawling this page"
            )
        delay = rules.crawl_delay(self._user_agent) or 0
        if delay > MAX_WAIT_SECONDS:
            raise CrawlError(
                FailureKind.ROBOTS_DISALLOWED,
                f"{url.host} asks for {delay:.0f} seconds between requests",
            )
        return delay

    async def sitemaps(self, page: httpx.URL) -> list[str]:
        robots_url = page.join("/robots.txt")
        listed = (await self._rules_for(robots_url)).sitemaps
        addresses = (absolute_url(str(robots_url), address) for address in listed)
        return list(dict.fromkeys(filter(None, addresses)))

    async def _rules_for(self, robots_url: httpx.URL) -> Protego:
        site = self._sites[robots_url]
        async with site.loading:
            if self._clock.monotonic() >= site.expires_at:
                site.outcome = await self._load(robots_url)
                site.expires_at = self._clock.monotonic() + REUSE_SECONDS
        if isinstance(site.outcome, CrawlError):
            raise site.outcome.copy() from site.outcome
        return site.outcome

    async def _load(self, robots_url: httpx.URL) -> Protego | CrawlError:
        try:
            content = await self._read(robots_url)
        except CrawlError as failure:
            if _stops_the_crawl_itself(failure):
                return failure
            if failure.status is not None and 400 <= failure.status < 500:
                return Protego.parse(ALLOW_EVERYTHING)
            return CrawlError(
                FailureKind.UNREACHABLE,
                f"Could not read robots.txt: {failure}",
                status=failure.status,
                retry_after_seconds=failure.retry_after_seconds,
            )
        return Protego.parse(content.decode("utf-8-sig", errors="replace"))


def _stops_the_crawl_itself(failure: CrawlError) -> bool:
    asked_for_a_long_wait = (
        failure.status == 429 and (failure.retry_after_seconds or 0) > MAX_WAIT_SECONDS
    )
    return failure.kind == FailureKind.BLOCKED_ADDRESS or asked_for_a_long_wait
