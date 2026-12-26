import asyncio
import math
from collections import defaultdict
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from news_feed.crawler.outside_world import Clock

MAX_WAIT_SECONDS = 60


@dataclass
class _HostQueue:
    turn: asyncio.Lock = field(default_factory=asyncio.Lock)
    last_started_at: float = -math.inf
    closed_until: float = -math.inf


class Pacer:
    """Gives each host one request at a time, with a gap between their starts."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._queues: defaultdict[str, _HostQueue] = defaultdict(_HostQueue)

    @asynccontextmanager
    async def turn(self, host: str, gap_seconds: float) -> AsyncGenerator[None]:
        queue = self._queues[host]
        async with queue.turn:
            ready_at = max(queue.last_started_at + gap_seconds, queue.closed_until)
            wait = ready_at - self._clock.monotonic()
            if wait > 0:
                await self._clock.sleep(wait)
            queue.last_started_at = self._clock.monotonic()
            yield

    def postpone(self, host: str, seconds: float) -> None:
        self._queues[host].closed_until = self._clock.monotonic() + seconds
