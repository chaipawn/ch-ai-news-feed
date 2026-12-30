import httpx


async def test_refuses_a_tool_that_does_not_exist(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "delete_articles", "arguments": {}},
        },
    )

    assert response.json()["error"]["message"] == "There is no tool called delete_articles."
