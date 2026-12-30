from collections.abc import Callable, Mapping
from datetime import datetime

from mcp.server import Server, ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp_types import (
    INVALID_PARAMS,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
    ToolAnnotations,
)
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from news_feed.agent_access.days import to_days
from news_feed.agent_access.inputs import Inputs, refuse_unknown_inputs
from news_feed.agent_access.reply import WARNING, nothing_matches, reply_parts
from news_feed.agent_access.sources import ids_of_source
from news_feed.articles import ArticleQuery, Articles, InvalidCursorError, InvalidQueryError

LIST_ARTICLES = Tool(
    name="list_articles",
    description=f"List the news articles the user has collected, newest first. {WARNING}",
    input_schema=Inputs.model_json_schema(),
    annotations=ToolAnnotations(read_only_hint=True),
)


def create_agent_server(
    articles_of_app: Callable[[], Articles], now: Callable[[], datetime]
) -> Server:
    async def list_tools(
        context: ServerRequestContext, params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        return ListToolsResult(tools=[LIST_ARTICLES])

    async def call_tool(
        context: ServerRequestContext, params: CallToolRequestParams
    ) -> CallToolResult:
        if params.name != LIST_ARTICLES.name:
            raise MCPError(INVALID_PARAMS, f"There is no tool called {params.name}.")
        try:
            parts = await run_in_threadpool(_list, articles_of_app(), params.arguments or {}, now())
        except ValidationError as error:
            first = error.errors()[0]
            return _result([f"{first['loc'][0]}: {first['msg']}"], is_refused=True)
        except InvalidCursorError:
            message = "next_page must be the marker from the earlier reply, unchanged."
            return _result([message], is_refused=True)
        except InvalidQueryError as error:
            return _result([str(error)], is_refused=True)
        return _result(parts, is_refused=False)

    return Server(
        "news-feed",
        instructions=f"News articles the user has collected from other websites. {WARNING}",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


def _list(articles: Articles, arguments: Mapping[str, object], now: datetime) -> list[str]:
    refuse_unknown_inputs(arguments)
    inputs = Inputs.model_validate(arguments)
    days = to_days(inputs.first_day, inputs.last_day, now)
    page = articles.list_articles(
        ArticleQuery(
            source_ids=ids_of_source(inputs.source, articles.list_sources()),
            text=inputs.search,
            limit=inputs.limit,
            cursor=inputs.next_page,
            since=days.since if days else None,
            until=days.until if days else None,
        )
    )
    if page.articles:
        return reply_parts(page, days)
    has_other_choices = bool(inputs.source or inputs.search or inputs.next_page)
    return [nothing_matches(days, has_other_choices, articles.newest_found_at())]


def _result(parts: list[str], is_refused: bool) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=part) for part in parts], is_error=is_refused
    )
