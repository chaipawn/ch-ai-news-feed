from typing import Any

import httpx


async def call(client: httpx.AsyncClient, tool: str, **inputs: str | float) -> dict[str, Any]:
    response = await client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": inputs},
        },
    )
    return response.json()


async def text_of_only_part(client: httpx.AsyncClient, **inputs: str | float) -> str:
    [part] = (await call(client, "list_articles", **inputs))["result"]["content"]
    return part["text"]


async def refusal(client: httpx.AsyncClient, **inputs: str | float) -> str:
    result = (await call(client, "list_articles", **inputs))["result"]
    assert result["isError"]
    [part] = result["content"]
    return part["text"]
