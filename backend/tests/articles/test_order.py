from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from articles.made_up_articles import ARTICLE, SOURCE, FakeClock
from news_feed.articles import ArticleQuery, Articles, ArticleTime, NewArticle

START_OF_26_DECEMBER_IN_BANGKOK = datetime(2026, 12, 25, 17, tzinfo=UTC)
START_OF_27_DECEMBER_IN_BANGKOK = datetime(2026, 12, 26, 17, tzinfo=UTC)
ONE_SECOND = timedelta(seconds=1)


def published(title: str, at: datetime, is_date_only: bool = False) -> NewArticle:
    return replace(
        ARTICLE,
        url=f"https://www.news.example/{title}",
        title=title,
        published_at=ArticleTime(at, is_date_only),
    )


def titles(articles: Articles) -> list[str]:
    return [article.title for article in articles.list_articles(ArticleQuery()).articles]


def assert_sorts_at(expected: datetime, articles: Articles, clock: FakeClock) -> None:
    clock.time += timedelta(days=30)
    articles.save(
        SOURCE.id,
        [
            published("just before", expected - ONE_SECOND),
            published("just after", expected + ONE_SECOND),
        ],
    )
    assert titles(articles) == ["just after", "subject", "just before"]


def test_orders_by_a_known_published_time(articles: Articles, clock: FakeClock) -> None:
    published_at = datetime(2026, 12, 20, 3, 30, tzinfo=UTC)

    articles.save(SOURCE.id, [published("subject", published_at)])

    assert_sorts_at(published_at, articles, clock)


def test_orders_a_known_time_seen_the_same_day_by_its_published_time(
    articles: Articles, clock: FakeClock
) -> None:
    clock.time = datetime(2026, 12, 26, 12, tzinfo=UTC)
    published_at = clock.time - timedelta(hours=3)

    articles.save(SOURCE.id, [published("subject", published_at)])

    assert_sorts_at(published_at, articles, clock)


@pytest.mark.parametrize(
    "first_seen",
    [
        START_OF_26_DECEMBER_IN_BANGKOK,
        datetime(2026, 12, 26, 5, tzinfo=UTC),
        START_OF_27_DECEMBER_IN_BANGKOK - ONE_SECOND,
    ],
)
def test_orders_a_date_seen_the_same_day_by_when_it_was_first_seen(
    articles: Articles, clock: FakeClock, first_seen: datetime
) -> None:
    clock.time = first_seen

    articles.save(
        SOURCE.id, [published("subject", START_OF_26_DECEMBER_IN_BANGKOK, is_date_only=True)]
    )

    assert_sorts_at(first_seen, articles, clock)


@pytest.mark.parametrize(
    "first_seen", [START_OF_27_DECEMBER_IN_BANGKOK, datetime(2026, 12, 30, 5, tzinfo=UTC)]
)
def test_orders_a_date_seen_on_a_later_day_by_the_start_of_that_date(
    articles: Articles, clock: FakeClock, first_seen: datetime
) -> None:
    clock.time = first_seen

    articles.save(
        SOURCE.id, [published("subject", START_OF_26_DECEMBER_IN_BANGKOK, is_date_only=True)]
    )

    assert_sorts_at(START_OF_26_DECEMBER_IN_BANGKOK, articles, clock)


def test_orders_an_article_without_a_date_by_when_it_was_first_seen(
    articles: Articles, clock: FakeClock
) -> None:
    first_seen = clock.time

    articles.save(SOURCE.id, [replace(ARTICLE, title="subject")])

    assert_sorts_at(first_seen, articles, clock)


@pytest.mark.parametrize("is_date_only", [False, True])
def test_orders_a_future_date_by_when_it_was_first_seen(
    articles: Articles, clock: FakeClock, is_date_only: bool
) -> None:
    first_seen = clock.time
    three_days_ahead = START_OF_26_DECEMBER_IN_BANGKOK + timedelta(days=3)

    articles.save(SOURCE.id, [published("subject", three_days_ahead, is_date_only)])

    assert_sorts_at(first_seen, articles, clock)


def test_orders_articles_with_the_same_time_by_the_latest_saved(articles: Articles) -> None:
    at = datetime(2026, 12, 20, tzinfo=UTC)

    articles.save(SOURCE.id, [published("first", at), published("second", at)])
    articles.save(SOURCE.id, [published("third", at)])

    assert titles(articles) == ["third", "second", "first"]
