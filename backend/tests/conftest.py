from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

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
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://localhost:8000"
        ) as client,
    ):
        yield client
