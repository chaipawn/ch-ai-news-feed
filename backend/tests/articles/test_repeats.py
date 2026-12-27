from dataclasses import replace

import pytest

from articles.made_up_articles import ARTICLE, SOURCE
from news_feed.articles import ArticleIdentity, ArticleQuery, Articles, SourceRef

OTHER_SOURCE = SourceRef(2, "Evening News")
LINK = "https://www.news.example/a/1"


def listed_links(articles: Articles) -> list[str]:
    return [article.url for article in articles.list_articles(ArticleQuery()).articles]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (LINK, LINK),
        (LINK, f"{LINK}#comments"),
        (LINK, f"{LINK}?utm_source=line&utm_medium=social"),
        (LINK, f"{LINK}?fbclid=abc"),
        (LINK, f"{LINK}?gclid=abc#top"),
        (f"{LINK}?utm_campaign=x", LINK),
        (f"{LINK}?id=7&page=2", f"{LINK}?id=7&utm_source=line&page=2"),
    ],
)
def test_treats_links_that_differ_only_by_tracking_or_fragment_as_the_same(
    articles: Articles, first: str, second: str
) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, url=first)])

    assert articles.save(SOURCE.id, [replace(ARTICLE, url=second)]) == 0
    assert listed_links(articles) == [first]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (f"{LINK}?id=1", f"{LINK}?id=2"),
        (LINK, f"{LINK}?id=1"),
        (LINK, f"{LINK}?my_utm_source=1"),
        (LINK, f"{LINK}?fbclid_id=1"),
        (LINK, "https://www.other.example/a/1"),
    ],
)
def test_treats_links_that_differ_in_any_other_way_as_different(
    articles: Articles, first: str, second: str
) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, url=first)])

    assert articles.save(SOURCE.id, [replace(ARTICLE, url=second)]) == 1


def test_recognises_an_article_by_its_canonical_link(articles: Articles) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, url=f"{LINK}?from=home", canonical_url=LINK)])

    repeat = replace(ARTICLE, url=f"{LINK}?from=feed", canonical_url=f"{LINK}?utm_source=feed")

    assert articles.save(SOURCE.id, [repeat]) == 0


def test_recognises_a_link_that_is_the_canonical_link_of_a_saved_article(
    articles: Articles,
) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, url=f"{LINK}?from=home", canonical_url=LINK)])

    assert articles.save(SOURCE.id, [replace(ARTICLE, url=LINK)]) == 0


def test_changes_nothing_when_saving_a_repeat(articles: Articles) -> None:
    articles.put_source(OTHER_SOURCE)
    articles.save(SOURCE.id, [ARTICLE])
    before = articles.list_articles(ArticleQuery())

    added = articles.save(OTHER_SOURCE.id, [replace(ARTICLE, title="New title", tags=("new",))])

    assert added == 0
    assert articles.list_articles(ArticleQuery()) == before


def test_counts_only_added_articles_when_a_batch_contains_repeats(articles: Articles) -> None:
    second = replace(ARTICLE, url="https://www.news.example/a/2")

    assert articles.save(SOURCE.id, [ARTICLE, second, ARTICLE]) == 2
    assert listed_links(articles) == [second.url, ARTICLE.url]


def test_keeps_the_same_story_from_two_sites_as_two_articles(articles: Articles) -> None:
    articles.put_source(OTHER_SOURCE)
    articles.save(SOURCE.id, [ARTICLE])

    same_story = replace(ARTICLE, url="https://www.other.example/story")

    assert articles.save(OTHER_SOURCE.id, [same_story]) == 1


def test_reports_only_links_not_saved_yet(articles: Articles) -> None:
    articles.save(SOURCE.id, [ARTICLE])
    new = ArticleIdentity("https://www.news.example/a/2")
    newer = ArticleIdentity("https://www.news.example/a/3")

    saved = ArticleIdentity(f"{ARTICLE.url}?utm_source=line")

    assert articles.unseen([newer, saved, new]) == [newer, new]


def test_knows_the_link_of_a_saved_article_with_another_canonical_link(articles: Articles) -> None:
    found_under = "https://www.news.example/short/1"
    articles.save(SOURCE.id, [replace(ARTICLE, url=found_under, canonical_url=LINK)])

    assert articles.unseen([ArticleIdentity(found_under)]) == []


def test_knows_a_second_link_that_turned_out_to_be_a_repeat(articles: Articles) -> None:
    second_link = "https://www.news.example/short/1"
    articles.save(SOURCE.id, [ARTICLE])
    articles.save(SOURCE.id, [replace(ARTICLE, url=second_link, canonical_url=LINK)])

    assert articles.unseen([ArticleIdentity(second_link)]) == []


def test_knows_an_article_by_its_canonical_link_when_its_link_is_new(articles: Articles) -> None:
    articles.save(SOURCE.id, [ARTICLE])

    assert articles.unseen([ArticleIdentity("https://www.news.example/short/1", LINK)]) == []
