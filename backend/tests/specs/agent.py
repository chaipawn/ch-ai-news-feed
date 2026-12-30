"""An AI agent, as the app sees one: an MCP client that talks to the real endpoint."""

import re
from collections.abc import AsyncGenerator, Generator
from contextlib import AbstractContextManager, asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import httpx2
from anyio.from_thread import BlockingPortal
from fastapi import FastAPI
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp_types import TextContent

from articles.made_up_articles import FakeClock
from news_feed.app import create_app

ADDRESS = "http://localhost:8000/mcp"
Protocol = Literal["auto", "legacy"]


@dataclass(frozen=True)
class Reply:
    is_refused: bool
    parts: tuple[str, ...]

    @property
    def about(self) -> str:
        return self.parts[0]

    @property
    def articles(self) -> list[dict[str, str]]:
        return [
            dict(line.split(": ", 1) for line in article.splitlines()) for article in self.parts[1:]
        ]

    @property
    def next_page(self) -> str | None:
        marker = re.search(r"next_page: (\S+)", self.about)
        return marker[1] if marker else None

    @property
    def headlines(self) -> list[str]:
        return [article["Headline"] for article in self.articles]


@dataclass(frozen=True)
class Offer:
    tools: tuple[tuple[str, bool], ...]
    other_kinds: tuple[str, ...]
    instructions: str
    tool_descriptions: str


class RunningApp(httpx2.AsyncBaseTransport):
    """The app at its address, which can restart while agents stay connected."""

    def __init__(self, database_path: Path, portal: BlockingPortal, clock: FakeClock) -> None:
        self._database_path = database_path
        self._portal = portal
        self._clock = clock
        self._start()

    def _start(self) -> None:
        self._app: FastAPI = create_app(
            self._database_path, self._database_path.parent, self._clock.now
        )
        self._running: AbstractContextManager[Any] = self._portal.wrap_async_context_manager(
            self._app.router.lifespan_context(self._app)
        )
        self._running.__enter__()

    def stop(self) -> None:
        self._running.__exit__(None, None, None)

    def restart(self) -> None:
        self.stop()
        self._start()

    def set_time(self, time: datetime) -> None:
        self._clock.time = time

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        return await httpx2.ASGITransport(self._app).handle_async_request(request)


class Agent:
    def __init__(self, client: Client, portal: BlockingPortal) -> None:
        self._client = client
        self._portal = portal

    def list_articles(self, **inputs: str | int) -> Reply:
        result = self._portal.call(self._client.call_tool, "list_articles", inputs)
        parts = [part.text for part in result.content if isinstance(part, TextContent)]
        return Reply(is_refused=bool(result.is_error), parts=tuple(parts))

    def ask_what_it_can_do(self) -> Offer:
        tools = self._portal.call(self._client.list_tools).tools
        capabilities = self._client.server_capabilities.model_dump(exclude_none=True)
        return Offer(
            tools=tuple(
                (tool.name, bool(tool.annotations and tool.annotations.read_only_hint))
                for tool in tools
            ),
            other_kinds=tuple(kind for kind in capabilities if kind != "tools"),
            instructions=self._client.instructions or "",
            tool_descriptions="\n".join(tool.description or "" for tool in tools),
        )


@contextmanager
def connected_agent(
    app: RunningApp, portal: BlockingPortal, protocol: Protocol = "auto"
) -> Generator[Agent]:
    with portal.wrap_async_context_manager(_connected_client(app, protocol)) as client:
        yield Agent(client, portal)


@asynccontextmanager
async def _connected_client(app: RunningApp, protocol: Protocol) -> AsyncGenerator[Client]:
    async with (
        httpx2.AsyncClient(transport=app) as http,
        Client(streamable_http_client(ADDRESS, http_client=http), mode=protocol) as client,
    ):
        yield client


def post_list_request(
    app: RunningApp, portal: BlockingPortal, headers: dict[str, str]
) -> httpx2.Response:
    async def post() -> httpx2.Response:
        async with httpx2.AsyncClient(transport=app) as http:
            return await http.post(
                ADDRESS,
                headers={"Accept": "application/json, text/event-stream"} | headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "list_articles", "arguments": {}},
                },
            )

    return portal.call(post)
