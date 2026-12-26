from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from typing import override

import httpcore
import httpx

from news_feed.crawler.addresses import is_public
from news_feed.crawler.bodies import ACCEPTED_ENCODING, read_body
from news_feed.crawler.models import CrawlError, FailureKind
from news_feed.crawler.outside_world import Clock, Network

USER_AGENT = "news-feed-crawler/0.1"
REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Accept-Encoding": ACCEPTED_ENCODING,
}
MAX_REDIRECTS = 5
MAX_RESPONSE_SECONDS = 15
ALLOWED_PORTS = {"http": 80, "https": 443}


@dataclass(frozen=True)
class FetchedResponse:
    url: httpx.URL
    media_type: str | None
    content: bytes


class Fetcher:
    def __init__(self, network: Network, clock: Clock) -> None:
        self._clock = clock
        self._transport = _PublicOnlyTransport(network, clock)

    async def fetch(self, url: str) -> FetchedResponse:
        target = _parse(url)
        for _ in range(MAX_REDIRECTS + 1):
            _require_allowed(target)
            response = await self._request(target)
            if isinstance(response, FetchedResponse):
                return response
            target = response
        raise CrawlError(FailureKind.HTTP_ERROR, f"More than {MAX_REDIRECTS} redirects")

    async def _request(self, url: httpx.URL) -> FetchedResponse | httpx.URL:
        """Return the response, or the address it redirects to."""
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
                raise CrawlError(
                    FailureKind.HTTP_ERROR,
                    f"{url.host} answered with status {response.status_code}",
                    status=response.status_code,
                )
            return FetchedResponse(url, _media_type(response), await read_body(response))
        finally:
            await response.aclose()


def _media_type(response: httpx.Response) -> str | None:
    content_type = response.headers.get("Content-Type")
    return content_type.partition(";")[0].strip().lower() if content_type else None


def _parse(url: str, base: httpx.URL | None = None) -> httpx.URL:
    try:
        return base.join(url) if base else httpx.URL(url)
    except httpx.InvalidURL as error:
        raise CrawlError(FailureKind.BLOCKED_ADDRESS, f"Not a valid URL: {error}") from error


def _require_allowed(url: httpx.URL) -> None:
    if url.scheme not in ALLOWED_PORTS or not url.host:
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
