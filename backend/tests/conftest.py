import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from articles.made_up_articles import FakeClock
from news_feed.app import create_app


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "test.db"


@pytest.fixture
def web_app_path(tmp_path: Path) -> Path:
    path = tmp_path / "web-app"
    (path / "assets").mkdir(parents=True)
    (path / "index.html").write_text("<h1>ข่าว</h1>", encoding="utf-8")
    (path / "assets" / "app.js").write_text("start()", encoding="utf-8")
    return path


@pytest.fixture
async def client(database_path: Path, web_app_path: Path) -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(database_path, web_app_path, FakeClock().now)
    async with (
        started_in_one_task(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://localhost:8000"
        ) as client,
    ):
        yield client


@asynccontextmanager
async def started_in_one_task(app: FastAPI) -> AsyncGenerator[None]:
    """Start and stop the app in the same task, as a web server does. pytest-asyncio uses two."""
    started, stopping = asyncio.Event(), asyncio.Event()

    async def run() -> None:
        async with app.router.lifespan_context(app):
            started.set()
            await stopping.wait()

    running = asyncio.create_task(run())
    starting = asyncio.create_task(started.wait())
    await asyncio.wait({running, starting}, return_when=asyncio.FIRST_COMPLETED)
    if running.done():
        starting.cancel()
        await running
    yield
    stopping.set()
    await running
