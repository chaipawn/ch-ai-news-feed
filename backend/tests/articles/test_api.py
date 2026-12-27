from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from articles.made_up_articles import ARTICLE, SOURCE, FakeClock
from news_feed.articles import Articles, ArticleTime, NewArticle, SourceRef
from news_feed.database import Database


async def test_lists_no_sources_at_first(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/article-sources")

    assert response.status_code == 200
    assert response.json() == []


async def test_lists_saved_sources(client: httpx.AsyncClient, database_path: Path) -> None:
    articles = Articles(Database(database_path), FakeClock().now)
    articles.put_source(SourceRef(1, "Morning News"))
    articles.put_source(SourceRef(2, "ข่าวเช้า"))

    response = await client.get("/api/article-sources")

    assert response.json() == [
        {"id": 1, "name": "Morning News"},
        {"id": 2, "name": "ข่าวเช้า"},
    ]


NOON = datetime(2026, 12, 20, 12, tzinfo=UTC)


@pytest.fixture
def articles(client: httpx.AsyncClient, database_path: Path) -> Articles:
    articles = Articles(Database(database_path), FakeClock().now)
    articles.put_source(SOURCE)
    return articles


def article(title: str, at: datetime = NOON, tags: tuple[str, ...] = ()) -> NewArticle:
    return replace(
        ARTICLE,
        url=f"https://www.news.example/{title}",
        title=title,
        published_at=ArticleTime(at, is_date_only=False),
        tags=tags,
    )


async def titles(client: httpx.AsyncClient, **parameters: str | int) -> list[str]:
    response = await client.get("/api/articles", params=parameters)
    assert response.status_code == 200
    return [article["title"] for article in response.json()["articles"]]


async def test_lists_no_articles_at_first(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/articles")

    assert response.status_code == 200
    assert response.json() == {"articles": [], "next_cursor": None}


async def test_returns_every_field_except_raw_metadata(
    client: httpx.AsyncClient, articles: Articles
) -> None:
    articles.save(
        SOURCE.id,
        [
            NewArticle(
                url="https://www.news.example/a/1?ref=home",
                canonical_url="https://www.news.example/a/1",
                title="ธนาคารกลางคงดอกเบี้ย",
                excerpt="<b>คง</b> ดอกเบี้ย",
                published_at=ArticleTime(datetime(2026, 12, 25, 17, tzinfo=UTC), is_date_only=True),
                updated_at=ArticleTime(
                    datetime(2026, 12, 26, 8, 5, tzinfo=UTC), is_date_only=False
                ),
                author="สมชาย ใจดี",
                section="เศรษฐกิจ",
                tags=("ดอกเบี้ย", "AI"),
                image_url="https://img.news.example/1.jpg",
                custom={"Place": ("Bangkok", "เชียงใหม่")},
                raw_metadata='{"meta": {}}',
            )
        ],
    )

    response = await client.get("/api/articles")

    assert response.json() == {
        "articles": [
            {
                "id": 1,
                "source": {"id": 1, "name": "Morning News"},
                "url": "https://www.news.example/a/1?ref=home",
                "canonical_url": "https://www.news.example/a/1",
                "title": "ธนาคารกลางคงดอกเบี้ย",
                "excerpt": "<b>คง</b> ดอกเบี้ย",
                "published_at": {"at": "2026-12-25T17:00:00Z", "is_date_only": True},
                "updated_at": {"at": "2026-12-26T08:05:00Z", "is_date_only": False},
                "author": "สมชาย ใจดี",
                "section": "เศรษฐกิจ",
                "tags": ["ดอกเบี้ย", "AI"],
                "image_url": "https://img.news.example/1.jpg",
                "custom": {"Place": ["Bangkok", "เชียงใหม่"]},
                "first_seen_at": "2026-12-26T12:00:00Z",
            }
        ],
        "next_cursor": None,
    }


async def test_filters_articles_by_source(client: httpx.AsyncClient, articles: Articles) -> None:
    articles.put_source(SourceRef(2, "Evening News"))
    articles.save(SOURCE.id, [article("morning")])
    articles.save(2, [article("evening")])

    assert await titles(client, source=2) == ["evening"]


async def test_filters_articles_by_tag(client: httpx.AsyncClient, articles: Articles) -> None:
    articles.save(SOURCE.id, [article("one", tags=("หุ้น",)), article("two", tags=("กีฬา",))])

    assert await titles(client, tag="หุ้น") == ["one"]


async def test_filters_articles_by_time_range(
    client: httpx.AsyncClient, articles: Articles
) -> None:
    hour = timedelta(hours=1)
    articles.save(
        SOURCE.id, [article("old", NOON - hour), article("match"), article("new", NOON + hour)]
    )

    found = await titles(client, since="2026-12-20T19:00:00+07:00", until="2026-12-20T13:00:00Z")

    assert found == ["match"]


async def test_searches_articles(client: httpx.AsyncClient, articles: Articles) -> None:
    articles.save(SOURCE.id, [article("ผ่านงบประมาณ"), article('100% "OR"')])

    assert await titles(client, q="งบ") == ["ผ่านงบประมาณ"]
    assert await titles(client, q='"OR" 100%') == ['100% "OR"']


async def test_pages_through_articles(client: httpx.AsyncClient, articles: Articles) -> None:
    articles.save(SOURCE.id, [article("first"), article("second"), article("third")])

    first_page = (await client.get("/api/articles", params={"limit": 2})).json()

    assert [article["title"] for article in first_page["articles"]] == ["third", "second"]
    assert await titles(client, limit=2, cursor=first_page["next_cursor"]) == ["first"]


@pytest.mark.parametrize(
    ("parameter", "value", "expected"),
    [
        ("source", "abc", "source"),
        ("source", "99999999999999999999", "out of range"),
        ("since", "yesterday", "since"),
        ("since", "2026-12-20T12:00:00", "since"),
        ("until", "2026-12-20", "until"),
        ("until", "0001-01-01T00:00:00+07:00", "out of range"),
        ("limit", "many", "limit"),
        ("limit", "0", "from 1 to 100"),
        ("limit", "101", "from 1 to 100"),
        ("cursor", "damaged", "next_cursor"),
        ("q", "a" * 501, "500"),
    ],
)
async def test_explains_an_invalid_value(
    client: httpx.AsyncClient, parameter: str, value: str, expected: str
) -> None:
    response = await client.get("/api/articles", params={parameter: value})

    assert response.status_code == 422
    assert list(response.json()) == ["error"]
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert expected in error["message"]
