from collections.abc import Callable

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
from starlette.concurrency import run_in_threadpool

from news_feed.agent_access.reply import WARNING, reply_parts
from news_feed.articles import ArticleQuery, Articles

LIST_ARTICLES = Tool(
    name="list_articles",
    description=f"List the news articles the user has collected, newest first. {WARNING}",
    input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    annotations=ToolAnnotations(read_only_hint=True),
)


def create_agent_server(articles_of_app: Callable[[], Articles]) -> Server:
    async def list_tools(
        context: ServerRequestContext, params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        return ListToolsResult(tools=[LIST_ARTICLES])

    async def call_tool(
        context: ServerRequestContext, params: CallToolRequestParams
    ) -> CallToolResult:
        if params.name != LIST_ARTICLES.name:
            raise MCPError(INVALID_PARAMS, f"There is no tool called {params.name}.")
        page = await run_in_threadpool(articles_of_app().list_articles, ArticleQuery())
        return CallToolResult(
            content=[TextContent(type="text", text=part) for part in reply_parts(page)]
        )

    return Server(
        "news-feed",
        instructions=f"News articles the user has collected from other websites. {WARNING}",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
