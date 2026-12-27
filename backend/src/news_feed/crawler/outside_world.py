import asyncio
import socket
import time
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import Protocol

import httpcore


class Network(Protocol):
    async def resolve(self, host: str) -> list[str]: ...

    async def connect(self, address: str, port: int) -> httpcore.AsyncNetworkStream: ...


class Clock(Protocol):
    def now(self) -> datetime: ...

    def monotonic(self) -> float: ...

    async def sleep(self, seconds: float) -> None: ...

    def timeout(self, seconds: float) -> AbstractAsyncContextManager[object]: ...


class SystemNetwork:
    async def resolve(self, host: str) -> list[str]:
        found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
        return list(dict.fromkeys(str(socket_address[0]) for *_, socket_address in found))

    async def connect(self, address: str, port: int) -> httpcore.AsyncNetworkStream:
        backend = httpcore.AnyIOBackend()
        assert isinstance(backend, httpcore.AsyncNetworkBackend)
        return await backend.connect_tcp(address, port)


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    def timeout(self, seconds: float) -> AbstractAsyncContextManager[object]:
        return asyncio.timeout(seconds)
