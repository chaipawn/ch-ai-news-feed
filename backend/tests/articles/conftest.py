from pathlib import Path

import pytest

from articles.made_up_articles import SOURCE, FakeClock
from news_feed.articles import Articles
from news_feed.database import Database


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def articles(tmp_path: Path, clock: FakeClock) -> Articles:
    articles = Articles(Database(tmp_path / "test.db"), clock.now)
    articles.put_source(SOURCE)
    return articles
