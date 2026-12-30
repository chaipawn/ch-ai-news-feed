from typing import Any

import httpx
import pytest


async def call(client: httpx.AsyncClient, tool: str, **inputs: str | int) -> dict[str, Any]:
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


async def refusal(client: httpx.AsyncClient, **inputs: str | int) -> str:
    result = (await call(client, "list_articles", **inputs))["result"]
    assert result["isError"]
    [part] = result["content"]
    return part["text"]


async def test_refuses_a_tool_that_does_not_exist(client: httpx.AsyncClient) -> None:
    answer = await call(client, "delete_articles")

    assert answer["error"]["message"] == "There is no tool called delete_articles."


@pytest.mark.parametrize("day", ["", "Today", "2026-1-5", "20261230", "2026-W53-3", "9999-12-31"])
async def test_refuses_a_day_written_another_way(client: httpx.AsyncClient, day: str) -> None:
    assert await refusal(client, first_day=day) == (
        f"{day} is not a valid day. Use today or a date like 2026-12-30."
    )


async def test_refuses_a_day_too_early_to_search(client: httpx.AsyncClient) -> None:
    message = await refusal(client, first_day="0001-01-01")

    assert message == "The source or a time is out of range."


async def test_says_which_input_has_the_wrong_type(client: httpx.AsyncClient) -> None:
    assert await refusal(client, first_day=5) == "first_day: Input should be a valid string"
