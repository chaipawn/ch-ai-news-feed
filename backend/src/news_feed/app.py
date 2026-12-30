from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from news_feed import articles
from news_feed.agent_access import create_agent_server
from news_feed.articles import Articles, InvalidQueryError
from news_feed.database import Database
from news_feed.errors import error_response
from news_feed.request_checks import RequestChecks

DATABASE_PATH = Path("data/news-feed.db")
WEB_APP_PATH = Path("../frontend/dist")


def create_app(database_path: Path, web_app_path: Path, now: Callable[[], datetime]) -> FastAPI:
    agent_server = create_agent_server(lambda: app.state.articles, now)
    agent_routes = agent_server.streamable_http_app(stateless_http=True, json_response=True).routes

    @asynccontextmanager
    async def start(app: FastAPI) -> AsyncGenerator[None]:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        app.state.articles = Articles(Database(database_path), now)
        async with agent_server.session_manager.run():
            yield

    app = FastAPI(title="News feed", lifespan=start)
    app.add_middleware(RequestChecks)
    app.add_exception_handler(RequestValidationError, _explain_invalid_value)
    app.add_exception_handler(InvalidQueryError, _explain_invalid_query)
    app.include_router(articles.router)
    app.mount("/api", error_response(404, "not_found", "There is nothing at this API address."))
    app.router.routes.extend(agent_routes)
    app.frontend("/", directory=web_app_path, fallback=None, check_dir=False)
    return app


async def _explain_invalid_value(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)
    first = error.errors()[0]
    return error_response(422, "invalid_request", f"{first['loc'][-1]}: {first['msg']}")


async def _explain_invalid_query(request: Request, error: Exception) -> JSONResponse:
    return error_response(422, "invalid_request", str(error))


def utc_now() -> datetime:
    return datetime.now(UTC)


app = create_app(DATABASE_PATH, WEB_APP_PATH, utc_now)
