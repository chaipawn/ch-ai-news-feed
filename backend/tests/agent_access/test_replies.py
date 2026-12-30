from pathlib import Path

import httpx
import pytest

from agent_access.calls import text_of_only_part
from articles.made_up_articles import ARTICLE, SOURCE, FakeClock
from news_feed.articles import Articles, SourceRef
from news_feed.database import Database


@pytest.fixture(autouse=True)
def articles(client: httpx.AsyncClient, database_path: Path) -> Articles:
    articles = Articles(Database(database_path), FakeClock().now)
    articles.put_source(SOURCE)
    articles.save(SOURCE.id, [ARTICLE])
    return articles


NEWEST = "The newest article was found on 26 December 2026, 19:00 Bangkok time."


@pytest.mark.parametrize(
    ("inputs", "asked_for"),
    [
        ({"search": "zzz"}, "these choices"),
        ({"search": "zzz", "first_day": "2026-12-26"}, "these choices for 26 December 2026"),
        (
            {"source": "Morning News", "first_day": "2026-12-25"},
            "these choices for 25 December 2026",
        ),
        (
            {"first_day": "2026-12-24", "last_day": "2026-12-25"},
            "24 December 2026 to 25 December 2026",
        ),
    ],
)
async def test_says_what_an_empty_list_was_asked_for(
    client: httpx.AsyncClient, inputs: dict[str, str], asked_for: str
) -> None:
    text = await text_of_only_part(client, **inputs)

    assert text == f"No articles match {asked_for}. {NEWEST}"


async def test_names_a_shared_source_name_once(
    client: httpx.AsyncClient, articles: Articles
) -> None:
    articles.put_source(SourceRef(2, SOURCE.name))

    text = await text_of_only_part(client, source="Other")

    assert text == "There is no source called Other. The sources are: Morning News."
