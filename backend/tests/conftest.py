from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from news_feed.app import create_app


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "test.db"


@pytest.fixture
async def client(database_path: Path) -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(database_path)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://localhost:8000"
        ) as client,
    ):
        yield client
