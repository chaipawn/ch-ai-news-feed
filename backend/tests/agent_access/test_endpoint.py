import httpx
import pytest

from agent_access.calls import call, refusal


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


@pytest.mark.parametrize("limit", [True, False])
async def test_refuses_a_limit_of_true_or_false(client: httpx.AsyncClient, limit: bool) -> None:
    assert await refusal(client, limit=limit) == "limit: Input should be a valid integer"


@pytest.mark.parametrize("limit", ["5", 5.0])
async def test_accepts_a_whole_number_written_another_way(
    client: httpx.AsyncClient, limit: str | float
) -> None:
    answer = await call(client, "list_articles", limit=limit)

    assert not answer["result"].get("isError")
