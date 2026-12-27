import json

import pytest

from crawler.article_pages import meta, news_article
from crawler.fake_internet import FakeInternet, Reply
from crawler.feed_documents import item, rss
from news_feed.crawler.__main__ import main

SITE = "https://www.news.example"
HOME = f"{SITE}/"
FEED = f"{SITE}/feed"
ARTICLES = [f"{SITE}/a/{number}" for number in range(1, 5)]


@pytest.fixture
def internet() -> FakeInternet:
    internet = FakeInternet()
    internet.add_site("www.news.example")
    internet.add_page(HOME, Reply(body=b"<p>Welcome</p>"))
    return internet


def add_feed(internet: FakeInternet, url: str = FEED) -> None:
    items = [item("<title>Listed</title>", link=link) for link in ARTICLES]
    internet.add_page(url, Reply(body=rss(*items).encode()))
    for link in ARTICLES:
        internet.add_page(link, article_page(f"Title of {link}"))


def article_page(title: str, *parts: str) -> Reply:
    return Reply(body=f"<title>{title}</title>{''.join(parts)}".encode())


def run(internet: FakeInternet, url: str = HOME) -> int:
    return main([url], internet.crawler())


def test_prints_every_candidate_and_three_articles_from_the_first(
    internet: FakeInternet, capsys: pytest.CaptureFixture[str]
) -> None:
    add_feed(internet)
    other_item = item("<title>Other</title>", link=f"{SITE}/other")
    internet.add_page(f"{SITE}/rss", Reply(body=rss(other_item).encode()))

    exit_code = run(internet)

    printed = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert [candidate["url"] for candidate in printed["candidates"]] == [FEED, f"{SITE}/rss"]
    assert [article["url"] for article in printed["articles"]] == ARTICLES[:3]


def test_prints_the_details_of_an_article_as_readable_json(
    internet: FakeInternet, capsys: pytest.CaptureFixture[str]
) -> None:
    add_feed(internet)
    page = article_page(
        "Any title",
        news_article(headline="น้ำท่วม", datePublished="2026-12-26T09:30:00+07:00"),
        meta("article:section", "ข่าว"),
    )
    internet.add_page(ARTICLES[0], page)

    run(internet)

    output = capsys.readouterr().out
    article = json.loads(output)["articles"][0]
    assert '"value": "น้ำท่วม"' in output
    assert article["title"] == {"value": "น้ำท่วม", "source": "json_ld"}
    assert article["published_at"]["value"] == {
        "at": "2026-12-26T02:30:00+00:00",
        "is_date_only": False,
    }
    assert article["raw_metadata"]["meta"] == {"article:section": ["ข่าว"]}


def test_prints_a_failed_article_with_its_error_type_among_the_others(
    internet: FakeInternet, capsys: pytest.CaptureFixture[str]
) -> None:
    add_feed(internet)
    internet.add_page(ARTICLES[1], Reply(404))

    exit_code = run(internet)

    first, failed, third = json.loads(capsys.readouterr().out)["articles"]
    assert exit_code == 0
    assert (first["url"], third["url"]) == (ARTICLES[0], ARTICLES[2])
    assert failed == {
        "url": ARTICLES[1],
        "error": "http_error",
        "message": "www.news.example answered with status 404",
    }


def test_stops_asking_for_articles_once_the_site_asks_for_a_long_wait(
    internet: FakeInternet, capsys: pytest.CaptureFixture[str]
) -> None:
    add_feed(internet)
    internet.add_page(ARTICLES[1], Reply(429, headers={"Retry-After": "3600"}))

    run(internet)

    articles = json.loads(capsys.readouterr().out)["articles"]
    assert [article["url"] for article in articles] == ARTICLES[:2]
    assert internet.requests[-1].url == ARTICLES[1]


def test_fails_with_a_message_when_the_site_offers_nothing(
    internet: FakeInternet, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = run(internet)

    printed = capsys.readouterr()
    assert exit_code == 1
    assert printed.out == ""
    assert f"No feed or news sitemap found for {HOME}" in printed.err


@pytest.mark.parametrize(
    ("url", "error"),
    [
        ("www.news.example", "blocked_address"),
        ("http://127.0.0.1/", "blocked_address"),
        ("https://unknown.example/", "unreachable"),
    ],
)
def test_fails_with_the_error_type_when_the_address_cannot_be_used(
    internet: FakeInternet, capsys: pytest.CaptureFixture[str], url: str, error: str
) -> None:
    exit_code = run(internet, url)

    printed = capsys.readouterr()
    assert exit_code == 1
    assert printed.out == ""
    assert printed.err.startswith(f"{error}: ")
