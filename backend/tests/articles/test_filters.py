from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from articles.made_up_articles import ARTICLE, SOURCE
from news_feed.articles import ArticleQuery, Articles, ArticleTime, NewArticle, SourceRef

OTHER_SOURCE = SourceRef(2, "Evening News")
NOON = datetime(2026, 12, 20, 12, tzinfo=UTC)
ONE_HOUR = timedelta(hours=1)


def article(
    title: str, at: datetime = NOON, tags: tuple[str, ...] = (), section: str | None = None
) -> NewArticle:
    return replace(
        ARTICLE,
        url=f"https://www.news.example/{title}",
        title=title,
        published_at=ArticleTime(at, is_date_only=False),
        tags=tags,
        section=section,
    )


def titles(articles: Articles, query: ArticleQuery) -> list[str]:
    return [article.title for article in articles.list_articles(query).articles]


def test_filters_by_source(articles: Articles) -> None:
    articles.put_source(OTHER_SOURCE)
    articles.save(SOURCE.id, [article("morning")])
    articles.save(OTHER_SOURCE.id, [article("evening")])

    assert titles(articles, ArticleQuery(source_ids=(OTHER_SOURCE.id,))) == ["evening"]


def test_filters_by_several_sources(articles: Articles) -> None:
    third = SourceRef(3, "Night News")
    articles.put_source(OTHER_SOURCE)
    articles.put_source(third)
    articles.save(SOURCE.id, [article("morning", NOON)])
    articles.save(OTHER_SOURCE.id, [article("evening", NOON + ONE_HOUR)])
    articles.save(third.id, [article("night", NOON + 2 * ONE_HOUR)])

    query = ArticleQuery(source_ids=(SOURCE.id, OTHER_SOURCE.id))
    assert titles(articles, query) == ["evening", "morning"]


def test_finds_nothing_for_an_unknown_source(articles: Articles) -> None:
    articles.save(SOURCE.id, [article("morning")])

    assert titles(articles, ArticleQuery(source_ids=(99,))) == []


def test_filters_by_a_tag_or_the_section(articles: Articles) -> None:
    articles.save(
        SOURCE.id,
        [
            article("tagged", tags=("หุ้น", "เศรษฐกิจ")),
            article("in section", section="เศรษฐกิจ"),
            article("neither", tags=("กีฬา",), section="ข่าว"),
        ],
    )

    assert titles(articles, ArticleQuery(tag="เศรษฐกิจ")) == ["in section", "tagged"]


@pytest.mark.parametrize("tag", ["tech", "Technology", "Te", "%", '"Tech"', ""])
def test_matches_a_whole_tag_exactly(articles: Articles, tag: str) -> None:
    articles.save(SOURCE.id, [article("any", tags=("Tech",), section="Tech")])

    assert titles(articles, ArticleQuery(tag=tag)) == []


def test_includes_the_start_of_a_time_range_and_excludes_its_end(articles: Articles) -> None:
    second = timedelta(seconds=1)
    articles.save(
        SOURCE.id,
        [
            article("before", NOON - second),
            article("at start", NOON),
            article("just inside", NOON + ONE_HOUR - second),
            article("at end", NOON + ONE_HOUR),
        ],
    )

    query = ArticleQuery(since=NOON, until=NOON + ONE_HOUR)

    assert titles(articles, query) == ["just inside", "at start"]


def test_filters_by_only_one_end_of_a_time_range(articles: Articles) -> None:
    articles.save(SOURCE.id, [article("old", NOON - ONE_HOUR), article("new", NOON)])

    assert titles(articles, ArticleQuery(since=NOON)) == ["new"]
    assert titles(articles, ArticleQuery(until=NOON)) == ["old"]


def test_compares_times_given_in_another_time_zone(articles: Articles) -> None:
    articles.save(SOURCE.id, [article("old", NOON - ONE_HOUR), article("new", NOON)])
    noon_in_bangkok = NOON.astimezone(timezone(timedelta(hours=7)))

    assert titles(articles, ArticleQuery(since=noon_in_bangkok)) == ["new"]


def test_filters_an_article_without_a_date_by_when_it_was_first_seen(articles: Articles) -> None:
    first_seen = datetime(2026, 12, 26, 12, tzinfo=UTC)
    articles.save(SOURCE.id, [ARTICLE])

    assert titles(articles, ArticleQuery(since=first_seen)) == [ARTICLE.title]
    assert titles(articles, ArticleQuery(until=first_seen)) == []


def test_combines_all_filters(articles: Articles) -> None:
    articles.put_source(OTHER_SOURCE)
    articles.save(
        SOURCE.id,
        [
            article("match", tags=("Tech",)),
            article("wrong tag", tags=("Sport",)),
            article("too old", NOON - ONE_HOUR, tags=("Tech",)),
            article("too new", NOON + ONE_HOUR, tags=("Tech",)),
        ],
    )
    articles.save(OTHER_SOURCE.id, [article("wrong source", tags=("Tech",))])

    query = ArticleQuery(source_ids=(SOURCE.id,), tag="Tech", since=NOON, until=NOON + ONE_HOUR)

    assert titles(articles, query) == ["match"]


def test_keeps_filtering_on_the_next_page(articles: Articles) -> None:
    articles.save(
        SOURCE.id,
        [
            article("first", tags=("Tech",)),
            article("other", tags=("Sport",)),
            article("last", tags=("Tech",)),
        ],
    )
    page = articles.list_articles(ArticleQuery(tag="Tech", limit=1))

    assert [article.title for article in page.articles] == ["last"]
    assert titles(articles, ArticleQuery(tag="Tech", limit=1, cursor=page.next_cursor)) == ["first"]
