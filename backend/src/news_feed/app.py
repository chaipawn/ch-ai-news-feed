from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI

from news_feed import articles
from news_feed.articles import Articles
from news_feed.database import Database
from news_feed.errors import error_response
from news_feed.request_checks import RequestChecks

DATABASE_PATH = Path("data/news-feed.db")
WEB_APP_PATH = Path("../frontend/dist")


def create_app(database_path: Path, web_app_path: Path, now: Callable[[], datetime]) -> FastAPI:
    @asynccontextmanager
    async def open_database(app: FastAPI) -> AsyncGenerator[None]:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        app.state.articles = Articles(Database(database_path), now)
        yield

    app = FastAPI(title="News feed", lifespan=open_database)
    app.add_middleware(RequestChecks)
    app.include_router(articles.router)
    app.mount("/api", error_response(404, "not_found", "There is nothing at this API address."))
    app.frontend("/", directory=web_app_path, fallback=None, check_dir=False)
    return app


def utc_now() -> datetime:
    return datetime.now(UTC)


app = create_app(DATABASE_PATH, WEB_APP_PATH, utc_now)
