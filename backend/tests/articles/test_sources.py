from pathlib import Path

import pytest

from articles.made_up_articles import FakeClock
from news_feed.articles import Articles, SourceRef
from news_feed.database import Database


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "test.db"


@pytest.fixture
def articles(path: Path) -> Articles:
    return Articles(Database(path), FakeClock().now)


def test_lists_no_sources_at_first(articles: Articles) -> None:
    assert articles.list_sources() == []


def test_lists_sources_by_name(articles: Articles) -> None:
    articles.put_source(SourceRef(1, "Morning News"))
    articles.put_source(SourceRef(2, "ข่าวเช้า"))
    articles.put_source(SourceRef(3, "daily Post"))

    assert articles.list_sources() == [
        SourceRef(3, "daily Post"),
        SourceRef(1, "Morning News"),
        SourceRef(2, "ข่าวเช้า"),
    ]


def test_renames_a_source_saved_again(articles: Articles) -> None:
    articles.put_source(SourceRef(1, "Old Name"))

    articles.put_source(SourceRef(1, "New Name"))

    assert articles.list_sources() == [SourceRef(1, "New Name")]


def test_keeps_sources_after_the_database_is_reopened(articles: Articles, path: Path) -> None:
    articles.put_source(SourceRef(1, "Morning News"))

    reopened = Articles(Database(path), FakeClock().now)

    assert reopened.list_sources() == [SourceRef(1, "Morning News")]
