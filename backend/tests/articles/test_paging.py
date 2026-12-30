from dataclasses import replace
from datetime import UTC, datetime, timedelta
from string import ascii_letters, digits

import pytest

from articles.made_up_articles import ARTICLE, SOURCE
from news_feed.articles import (
    ArticleQuery,
    Articles,
    ArticleTime,
    InvalidQueryError,
    NewArticle,
)

START = datetime(2026, 12, 1, tzinfo=UTC)


def article(number: int, at: datetime = START) -> NewArticle:
    return replace(
        ARTICLE,
        url=f"https://www.news.example/a/{number}",
        title=str(number),
        published_at=ArticleTime(at, is_date_only=False),
    )


def test_returns_each_of_500_articles_once_while_new_ones_are_saved(articles: Articles) -> None:
    articles.save(
        SOURCE.id, [article(number, START + timedelta(hours=number % 7)) for number in range(500)]
    )
    page = articles.list_articles(ArticleQuery())
    seen = [article.title for article in page.articles]
    new_number = 1000

    while page.next_cursor:
        articles.save(SOURCE.id, [article(new_number, START + timedelta(days=1))])
        new_number += 1
        page = articles.list_articles(ArticleQuery(cursor=page.next_cursor))
        seen += [article.title for article in page.articles]

    assert len(seen) == 500
    assert set(seen) == {str(number) for number in range(500)}


@pytest.mark.parametrize(("saved", "listed"), [(29, 29), (30, 30), (31, 30)])
def test_holds_30_articles_by_default(articles: Articles, saved: int, listed: int) -> None:
    articles.save(SOURCE.id, [article(number) for number in range(saved)])

    assert len(articles.list_articles(ArticleQuery()).articles) == listed


@pytest.mark.parametrize("limit", [1, 100])
def test_holds_as_many_articles_as_asked(articles: Articles, limit: int) -> None:
    articles.save(SOURCE.id, [article(number) for number in range(101)])

    assert len(articles.list_articles(ArticleQuery(limit=limit)).articles) == limit


@pytest.mark.parametrize("saved", [0, 1, 2])
def test_has_no_cursor_on_the_last_page(articles: Articles, saved: int) -> None:
    articles.save(SOURCE.id, [article(number) for number in range(saved)])

    assert articles.list_articles(ArticleQuery(limit=2)).next_cursor is None


@pytest.mark.parametrize("limit", [-1, 0, 101])
def test_refuses_a_limit_outside_1_to_100(articles: Articles, limit: int) -> None:
    with pytest.raises(InvalidQueryError, match="from 1 to 100"):
        articles.list_articles(ArticleQuery(limit=limit))


@pytest.mark.parametrize(
    "damaged",
    [
        "",
        "2",
        "not a cursor",
        "ข่าว",
        "AAAA",
        "MSAyMDI2LTEyLTAx",
        "MSAyMDI2LTEyLTAxVDAwOjAwOjAw",
        "OTk5OTk5OTk5OTk5OTk5OTk5OTk5OSAyMDI2LTEyLTAxVDAwOjAwOjAwLjAwMDAwMCswMDowMA==",
    ],
)
def test_refuses_a_damaged_cursor(articles: Articles, damaged: str) -> None:
    with pytest.raises(InvalidQueryError, match="next_cursor"):
        articles.list_articles(ArticleQuery(cursor=damaged))


def test_refuses_a_cursor_with_its_end_cut_off(articles: Articles) -> None:
    articles.save(SOURCE.id, [article(number) for number in range(2)])
    cursor = articles.list_articles(ArticleQuery(limit=1)).next_cursor
    assert cursor is not None

    for length in range(len(cursor)):
        with pytest.raises(InvalidQueryError):
            articles.list_articles(ArticleQuery(cursor=cursor[:length]))


def test_refuses_a_cursor_with_any_one_character_changed(articles: Articles) -> None:
    articles.save(SOURCE.id, [article(number) for number in range(2)])
    cursor = articles.list_articles(ArticleQuery(limit=1)).next_cursor
    assert cursor is not None

    for place, original in enumerate(cursor):
        for letter in set(ascii_letters + digits + "-_=") - {original}:
            with pytest.raises(InvalidQueryError):
                articles.list_articles(
                    ArticleQuery(cursor=cursor[:place] + letter + cursor[place + 1 :])
                )
