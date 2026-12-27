from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from news_feed import articles
from news_feed.articles import Articles
from news_feed.database import Database
from news_feed.request_checks import RequestChecks

DATABASE_PATH = Path("data/news-feed.db")


def create_app(database_path: Path) -> FastAPI:
    @asynccontextmanager
    async def open_database(app: FastAPI) -> AsyncGenerator[None]:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        app.state.articles = Articles(Database(database_path))
        yield

    app = FastAPI(title="News feed", lifespan=open_database)
    app.add_middleware(RequestChecks)
    app.include_router(articles.router)
    return app


app = create_app(DATABASE_PATH)
