import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from articles.made_up_articles import ARTICLE, SOURCE, FakeClock
from news_feed.articles import (
    Article,
    ArticleQuery,
    Articles,
    ArticleTime,
    InvalidArticleError,
    NewArticle,
    SourceRef,
)


def listed(articles: Articles) -> tuple[Article, ...]:
    return articles.list_articles(ArticleQuery()).articles


def test_lists_no_articles_at_first(articles: Articles) -> None:
    assert listed(articles) == ()


def test_returns_every_field_except_raw_metadata(articles: Articles, clock: FakeClock) -> None:
    clock.time = datetime(2026, 12, 26, 9, 30, 15, 123456, tzinfo=UTC)
    published_at = ArticleTime(datetime(2026, 12, 25, 17, tzinfo=UTC), is_date_only=True)
    updated_at = ArticleTime(datetime(2026, 12, 26, 8, 5, tzinfo=UTC), is_date_only=False)

    articles.save(
        SOURCE.id,
        [
            NewArticle(
                url="https://www.news.example/a/1?ref=home",
                canonical_url="https://www.news.example/a/1",
                title="ธนาคารกลางคงดอกเบี้ย",
                excerpt="คณะกรรมการมีมติ <b>คง</b> ดอกเบี้ย",
                published_at=published_at,
                updated_at=updated_at,
                author="สมชาย ใจดี",
                section="เศรษฐกิจ",
                tags=("ดอกเบี้ย", 'the "big" one'),
                image_url="https://img.news.example/1.jpg",
                custom={"ผู้ให้สัมภาษณ์": ("สมหญิง", "John"), "Place": ("Bangkok",)},
                raw_metadata='{"meta": {}}',
            )
        ],
    )

    (article,) = listed(articles)
    assert article == Article(
        id=article.id,
        source=SOURCE,
        url="https://www.news.example/a/1?ref=home",
        canonical_url="https://www.news.example/a/1",
        title="ธนาคารกลางคงดอกเบี้ย",
        excerpt="คณะกรรมการมีมติ <b>คง</b> ดอกเบี้ย",
        published_at=published_at,
        updated_at=updated_at,
        author="สมชาย ใจดี",
        section="เศรษฐกิจ",
        tags=("ดอกเบี้ย", 'the "big" one'),
        image_url="https://img.news.example/1.jpg",
        custom={"ผู้ให้สัมภาษณ์": ("สมหญิง", "John"), "Place": ("Bangkok",)},
        first_seen_at=datetime(2026, 12, 26, 9, 30, 15, 123456, tzinfo=UTC),
    )


def test_keeps_missing_fields_empty(articles: Articles, clock: FakeClock) -> None:
    articles.save(SOURCE.id, [ARTICLE])

    (article,) = listed(articles)
    assert article == Article(
        id=article.id,
        source=SOURCE,
        url="https://www.news.example/a/1",
        canonical_url=None,
        title="Any title",
        excerpt=None,
        published_at=None,
        updated_at=None,
        author=None,
        section=None,
        tags=(),
        image_url=None,
        custom={},
        first_seen_at=clock.time,
    )


def test_returns_times_in_utc(articles: Articles) -> None:
    in_bangkok = datetime(2026, 12, 26, 14, 30, tzinfo=timezone(timedelta(hours=7)))

    articles.save(
        SOURCE.id, [replace(ARTICLE, published_at=ArticleTime(in_bangkok, is_date_only=False))]
    )

    (article,) = listed(articles)
    assert article.published_at is not None
    assert article.published_at.at.isoformat() == "2026-12-26T07:30:00+00:00"


def test_reports_how_many_articles_were_added(articles: Articles) -> None:
    second = replace(ARTICLE, url="https://www.news.example/a/2")

    assert articles.save(SOURCE.id, [ARTICLE, second]) == 2


def test_labels_articles_with_the_current_source_name(articles: Articles) -> None:
    articles.save(SOURCE.id, [ARTICLE])

    articles.put_source(SourceRef(SOURCE.id, "New Name"))

    assert [article.source for article in listed(articles)] == [SourceRef(SOURCE.id, "New Name")]


def test_refuses_an_article_from_an_unknown_source(articles: Articles) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        articles.save(99, [ARTICLE])


UNUSABLE_LINKS = [
    "",
    "/a/1",
    "//www.news.example/a/1",
    "www.news.example/a/1",
    "https://",
    "https://[broken/a/1",
    "ftp://www.news.example/a/1",
    "file:///etc/passwd",
    "javascript:alert(1)",
    " javascript:alert(1)",
    "data:text/html,hello",
]


@pytest.mark.parametrize("url", UNUSABLE_LINKS)
def test_refuses_an_article_link_that_is_not_a_web_link(articles: Articles, url: str) -> None:
    with pytest.raises(InvalidArticleError, match="http"):
        articles.save(SOURCE.id, [replace(ARTICLE, url=url)])


def test_saves_nothing_from_a_batch_with_a_refused_article(articles: Articles) -> None:
    with pytest.raises(InvalidArticleError):
        articles.save(SOURCE.id, [ARTICLE, replace(ARTICLE, url="javascript:alert(1)")])

    assert listed(articles) == ()


@pytest.mark.parametrize("url", ["http://www.news.example/a/1", "HTTPS://www.news.example/a/1"])
def test_accepts_http_and_https_links(articles: Articles, url: str) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, url=url, image_url=url)])

    assert [(article.url, article.image_url) for article in listed(articles)] == [(url, url)]


@pytest.mark.parametrize("url", UNUSABLE_LINKS)
def test_drops_an_unusable_image_link_and_keeps_the_article(articles: Articles, url: str) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, image_url=url)])

    assert [(article.url, article.image_url) for article in listed(articles)] == [
        (ARTICLE.url, None)
    ]


def test_drops_an_unusable_canonical_link_and_keeps_the_article(articles: Articles) -> None:
    articles.save(SOURCE.id, [replace(ARTICLE, canonical_url="javascript:alert(1)")])

    assert [(article.url, article.canonical_url) for article in listed(articles)] == [
        (ARTICLE.url, None)
    ]
