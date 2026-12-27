import asyncio
import math
import ssl
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from typing import override

import httpcore

from news_feed.crawler import Crawler

HTML = {"Content-Type": "text/html; charset=utf-8"}


@dataclass(frozen=True)
class Reply:
    status: int = 200
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=lambda: HTML)
    piece_size: int = 65536
    seconds_per_piece: float = 0


NOT_FOUND = Reply(404)


def redirect(location: str) -> Reply:
    return Reply(302, headers={"Location": location})


@dataclass(frozen=True)
class SeenRequest:
    url: str
    started_at: float
    headers: Mapping[str, str]


class FakeClock:
    """Time that moves only when something waits."""

    def __init__(self) -> None:
        self.elapsed = 0.0
        self._deadlines: dict[asyncio.Task[object] | None, float] = {}

    def now(self) -> datetime:
        return datetime(2026, 12, 26, 12, 0, tzinfo=UTC) + timedelta(seconds=self.elapsed)

    def monotonic(self) -> float:
        return self.elapsed

    async def sleep(self, seconds: float) -> None:
        wake_at = self.elapsed + seconds
        deadline = self._deadlines.get(asyncio.current_task(), math.inf)
        if wake_at >= deadline:
            self.elapsed = max(self.elapsed, deadline)
            raise TimeoutError
        await asyncio.sleep(0)
        self.elapsed = max(self.elapsed, wake_at)

    @asynccontextmanager
    async def timeout(self, seconds: float) -> AsyncGenerator[None]:
        task = asyncio.current_task()
        outer = self._deadlines.get(task, math.inf)
        self._deadlines[task] = min(outer, self.elapsed + seconds)
        try:
            yield
        finally:
            self._deadlines[task] = outer


class FakeInternet:
    """Name lookups and connections to made-up sites, which also record what reached them."""

    def __init__(self) -> None:
        self.clock = FakeClock()
        self.connections: list[tuple[str, int]] = []
        self.requests: list[SeenRequest] = []
        self.bytes_sent = 0
        self.refusing_addresses: set[str] = set()
        self.silent_addresses: set[str] = set()
        self._addresses: dict[str, list[str]] = {}
        self._certificate_names: dict[str, str] = {}
        self._replies: dict[str, list[Reply]] = {}

    def crawler(self) -> Crawler:
        return Crawler(network=self, clock=self.clock)

    def add_site(
        self,
        host: str,
        addresses: tuple[str, ...] = ("93.184.216.34",),
        certificate_name: str | None = None,
    ) -> None:
        self._addresses[host] = list(addresses)
        for address in addresses:
            self._certificate_names[address] = certificate_name or host

    def add_page(self, url: str, *replies: Reply) -> None:
        """Give each reply once, in order, then keep repeating the last one."""
        self._replies[url] = list(replies)

    def requested(self, url: str) -> list[SeenRequest]:
        return [request for request in self.requests if request.url == url]

    async def resolve(self, host: str) -> list[str]:
        try:
            return [str(ip_address(host))]
        except ValueError:
            pass
        host.encode("idna")
        if host not in self._addresses:
            raise OSError("Name or service not known")
        return self._addresses[host]

    async def connect(self, address: str, port: int) -> httpcore.AsyncNetworkStream:
        self.connections.append((address, port))
        if address in self.refusing_addresses:
            raise httpcore.ConnectError("Connection refused")
        if address in self.silent_addresses:
            await self.clock.sleep(3600)
        return _FakeConnection(self, address)

    def certificate_name(self, address: str) -> str | None:
        return self._certificate_names.get(address)

    def reply_to(self, request: SeenRequest) -> Reply:
        self.requests.append(request)
        replies = self._replies.get(request.url, [NOT_FOUND])
        return replies.pop(0) if len(replies) > 1 else replies[0]


class _FakeConnection(httpcore.AsyncNetworkStream):
    def __init__(self, internet: FakeInternet, address: str) -> None:
        self._internet = internet
        self._address = address
        self._scheme = "http"
        self._received = b""
        self._outgoing: list[bytes] = []
        self._seconds_per_piece = 0.0

    @override
    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> httpcore.AsyncNetworkStream:
        checks_name = ssl_context.check_hostname and ssl_context.verify_mode == ssl.CERT_REQUIRED
        if checks_name and server_hostname != self._internet.certificate_name(self._address):
            raise httpcore.ConnectError("certificate is not valid for this host name")
        self._scheme = "https"
        return self

    @override
    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        if not buffer:
            return
        self._received += buffer
        if self._received.endswith(b"\r\n\r\n"):
            self._outgoing = self._respond()

    @override
    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        if not self._outgoing:
            return b""
        await self._internet.clock.sleep(self._seconds_per_piece)
        piece = self._outgoing.pop(0)
        self._internet.bytes_sent += len(piece)
        return piece

    async def aclose(self) -> None:
        self._outgoing = []

    def _respond(self) -> list[bytes]:
        request_line, *header_lines = self._received.decode("ascii").strip().split("\r\n")
        headers = dict(line.lower().split(": ", 1) for line in header_lines)
        target = request_line.split(" ")[1]
        reply = self._internet.reply_to(
            SeenRequest(
                url=f"{self._scheme}://{headers['host']}{target}",
                started_at=self._internet.clock.monotonic(),
                headers=headers,
            )
        )
        head = [f"HTTP/1.1 {reply.status} Reply", "Connection: close"]
        head += [f"{name}: {value}" for name, value in reply.headers.items()]
        self._seconds_per_piece = reply.seconds_per_piece
        starts = range(0, len(reply.body), reply.piece_size)
        pieces = [reply.body[start : start + reply.piece_size] for start in starts]
        return ["\r\n".join([*head, "", ""]).encode("ascii"), *pieces]
