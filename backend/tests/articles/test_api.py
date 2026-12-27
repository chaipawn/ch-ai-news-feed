from pathlib import Path

import httpx

from articles.made_up_articles import FakeClock
from news_feed.articles import Articles, SourceRef
from news_feed.database import Database


async def test_lists_no_sources_at_first(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/article-sources")

    assert response.status_code == 200
    assert response.json() == []


async def test_lists_saved_sources(client: httpx.AsyncClient, database_path: Path) -> None:
    articles = Articles(Database(database_path), FakeClock().now)
    articles.put_source(SourceRef(1, "Morning News"))
    articles.put_source(SourceRef(2, "ข่าวเช้า"))

    response = await client.get("/api/article-sources")

    assert response.json() == [
        {"id": 1, "name": "Morning News"},
        {"id": 2, "name": "ข่าวเช้า"},
    ]
