from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import override

import httpcore
import httpx

from news_feed.crawler.addresses import is_public
from news_feed.crawler.bodies import ACCEPTED_ENCODING, read_body
from news_feed.crawler.models import CrawlError, FailureKind
from news_feed.crawler.outside_world import Clock, Network
from news_feed.crawler.pacing import Pacer
from news_feed.crawler.robots import RobotsGate

USER_AGENT = "news-feed-crawler/0.1"
REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Accept-Encoding": ACCEPTED_ENCODING,
}
MAX_REDIRECTS = 5
MAX_RESPONSE_SECONDS = 15
MIN_GAP_SECONDS = 2
MAX_RETRIES = 2
TEMPORARY_STATUSES = {429, 503}
ALLOWED_PORTS = {"http": 80, "https": 443}
WEB_PAGE_TYPES = {None, "text/html", "application/xhtml+xml"}


@dataclass(frozen=True)
class FetchedResponse:
    url: httpx.URL
    media_type: str | None
    charset: str | None
    content: bytes

    @property
    def is_web_page(self) -> bool:
        return self.media_type in WEB_PAGE_TYPES


type Fetch = Callable[[str], Awaitable[FetchedResponse]]


class Fetcher:
    def __init__(self, network: Network, clock: Clock) -> None:
        self._clock = clock
        self._pacer = Pacer(clock)
        self._robots = RobotsGate(USER_AGENT, clock, self._read_robots_txt)
        self._transport = _PublicOnlyTransport(network, clock)

    async def fetch(
        self, url: str, long_waits: Mapping[str, CrawlError] | None = None
    ) -> FetchedResponse:
        """Send nothing to a host in `long_waits`, even after a redirect, but raise its failure."""

        async def required_delay(hop: httpx.URL) -> float:
            if long_waits and hop.host in long_waits:
                raise long_waits[hop.host].copy()
            return await self._robots.required_delay(hop)

        return await self._follow(_parse(url), required_delay)

    async def sitemaps_in_robots_txt(self, page: httpx.URL) -> list[str]:
        return await self._robots.sitemaps(page)

    async def _read_robots_txt(self, url: httpx.URL) -> bytes:
        async def no_delay(_: httpx.URL) -> float:
            return 0

        return (await self._follow(url, no_delay)).content

    async def _follow(
        self, url: httpx.URL, required_delay: Callable[[httpx.URL], Awaitable[float]]
    ) -> FetchedResponse:
        for _ in range(MAX_REDIRECTS + 1):
            _require_allowed(url)
            gap = max(MIN_GAP_SECONDS, await required_delay(url))
            response = await self._request_politely(url, gap)
            if isinstance(response, FetchedResponse):
                return response
            url = response
        raise CrawlError(FailureKind.HTTP_ERROR, f"More than {MAX_REDIRECTS} redirects")

    async def _request_politely(
        self, url: httpx.URL, gap_seconds: float
    ) -> FetchedResponse | httpx.URL:
        """Return the response, or the address it redirects to."""
        retries_left = MAX_RETRIES
        while True:
            async with self._pacer.turn(url.host, gap_seconds):
                try:
                    return await self._request(url)
                except CrawlError as failure:
                    if not _is_temporary(failure) or failure.asks_for_long_wait:
                        raise
                    self._pacer.postpone(url.host, failure.retry_after_seconds or 0)
                    if retries_left == 0:
                        raise
            retries_left -= 1

    async def _request(self, url: httpx.URL) -> FetchedResponse | httpx.URL:
        try:
            async with self._clock.timeout(MAX_RESPONSE_SECONDS):
                return await self._send(url)
        except (TimeoutError, httpcore.TimeoutException) as error:
            raise CrawlError(FailureKind.TIMEOUT, f"{url.host} took too long to answer") from error
        except (OSError, httpcore.NetworkError, httpcore.ProtocolError) as error:
            raise CrawlError(
                FailureKind.UNREACHABLE, f"Could not reach {url.host}: {error}"
            ) from error

    async def _send(self, url: httpx.URL) -> FetchedResponse | httpx.URL:
        response = await self._transport.handle_async_request(
            httpx.Request("GET", url, headers=REQUEST_HEADERS)
        )
        try:
            if response.has_redirect_location:
                return _parse(response.headers["Location"], base=url)
            if not response.is_success:
                raise self._status_failure(url, response)
            return FetchedResponse(
                url, _media_type(response), response.charset_encoding, await read_body(response)
            )
        finally:
            await response.aclose()

    def _status_failure(self, url: httpx.URL, response: httpx.Response) -> CrawlError:
        message = f"{url.host} answered with status {response.status_code}"
        wait = _retry_after_seconds(response, self._clock.now())
        if wait is not None:
            message += f" and asked for a wait of {wait:.0f} seconds"
        return CrawlError(
            FailureKind.HTTP_ERROR,
            message,
            status=response.status_code,
            retry_after_seconds=wait,
            host=url.host,
        )


class FetchSession:
    """Fetches for one task, and leaves a host alone once it asks for a long wait."""

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher
        self._long_waits: dict[str, CrawlError] = {}

    @property
    def first_long_wait(self) -> CrawlError | None:
        return next(iter(self._long_waits.values()), None)

    async def fetch(self, url: str) -> FetchedResponse:
        try:
            return await self._fetcher.fetch(url, self._long_waits)
        except CrawlError as failure:
            if failure.host and failure.asks_for_long_wait:
                self._long_waits.setdefault(failure.host, failure)
            raise


def _is_temporary(failure: CrawlError) -> bool:
    return failure.kind == FailureKind.TIMEOUT or failure.status in TEMPORARY_STATUSES


def _retry_after_seconds(response: httpx.Response, now: datetime) -> float | None:
    value = response.headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        retry_at = parsedate_to_datetime(value)
    except ValueError, OverflowError:
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    return max(0.0, (retry_at - now).total_seconds())


def _media_type(response: httpx.Response) -> str | None:
    content_type = response.headers.get("Content-Type")
    return content_type.partition(";")[0].strip().lower() if content_type else None


def _parse(url: str, base: httpx.URL | None = None) -> httpx.URL:
    try:
        parsed = base.join(url) if base else httpx.URL(url)
        has_host = bool(parsed.host)
        parsed.raw_host.decode("ascii").encode("idna")
    except (httpx.InvalidURL, ValueError) as error:
        raise CrawlError(FailureKind.BLOCKED_ADDRESS, f"Not a valid URL: {error}") from error
    if not has_host:
        raise CrawlError(FailureKind.BLOCKED_ADDRESS, "The URL has no host name")
    return parsed


def _require_allowed(url: httpx.URL) -> None:
    if url.scheme not in ALLOWED_PORTS:
        raise CrawlError(FailureKind.BLOCKED_ADDRESS, "Only http and https URLs are allowed")
    if url.port is not None and url.port not in ALLOWED_PORTS.values():
        raise CrawlError(FailureKind.BLOCKED_ADDRESS, "Only ports 80 and 443 are allowed")


class _PublicOnlyTransport(httpx.AsyncBaseTransport):
    def __init__(self, network: Network, clock: Clock) -> None:
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(trust_env=False),
            max_connections=None,
            max_keepalive_connections=0,
            network_backend=_PublicOnlyBackend(network, clock),
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._pool.handle_async_request(
            httpcore.Request(
                method=request.method,
                url=httpcore.URL(
                    scheme=request.url.raw_scheme,
                    host=request.url.raw_host,
                    port=request.url.port,
                    target=request.url.raw_path,
                ),
                headers=request.headers.raw,
                content=request.stream,
                extensions=request.extensions,
            )
        )
        return httpx.Response(
            status_code=response.status,
            headers=response.headers,
            stream=_ResponseStream(response),
        )


class _ResponseStream(httpx.AsyncByteStream):
    def __init__(self, response: httpcore.Response) -> None:
        self._response = response

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for part in self._response.aiter_stream():
            yield part

    async def aclose(self) -> None:
        await self._response.aclose()


class _PublicOnlyBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, network: Network, clock: Clock) -> None:
        self._network = network
        self._clock = clock

    @override
    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        addresses = await self._network.resolve(host)
        if not all(is_public(address) for address in addresses):
            raise CrawlError(FailureKind.BLOCKED_ADDRESS, f"{host} is not a public address")
        last_failure: Exception = OSError("no addresses found")
        for address in addresses:
            try:
                async with self._clock.timeout(MAX_RESPONSE_SECONDS / len(addresses)):
                    return await self._network.connect(address, port)
            except (TimeoutError, httpcore.ConnectError, httpcore.ConnectTimeout) as error:
                last_failure = error
        raise last_failure
