import asyncio
from itertools import pairwise

import pytest

from crawler.fake_internet import HTML, FakeInternet, Reply, redirect
from news_feed.crawler import ArticleLink, ArticlePage, Crawler, CrawlError, FailureKind

A = "https://news.example/a"
B = "https://news.example/b"
OTHER_HOST = "https://other.example/a"
FOUND = Reply(body=b"hello")


@pytest.fixture
def internet() -> FakeInternet:
    internet = FakeInternet()
    internet.add_site("news.example", addresses=("93.184.216.34",))
    internet.add_site("other.example", addresses=("93.184.216.35",))
    for url in (A, B, OTHER_HOST):
        internet.add_page(url, FOUND)
    return internet


async def fetch(crawler: Crawler, url: str) -> ArticlePage:
    return await crawler.fetch_article(ArticleLink(url))


async def failure_of(crawler: Crawler, url: str) -> CrawlError:
    with pytest.raises(CrawlError) as failure:
        await fetch(crawler, url)
    return failure.value


def start_of(internet: FakeInternet, url: str) -> float:
    return internet.requested(url)[0].started_at


def gaps_between_requests(internet: FakeInternet, url: str) -> list[float]:
    starts = [request.started_at for request in internet.requested(url)]
    return [later - earlier for earlier, later in pairwise(starts)]


async def test_waits_two_seconds_between_requests_to_a_host(internet: FakeInternet) -> None:
    crawler = internet.crawler()

    await fetch(crawler, A)
    await fetch(crawler, B)

    assert start_of(internet, B) - start_of(internet, A) == 2


async def test_does_not_wait_when_two_seconds_have_already_passed(internet: FakeInternet) -> None:
    crawler = internet.crawler()

    await fetch(crawler, A)
    await internet.clock.sleep(10)
    await fetch(crawler, B)

    assert start_of(internet, B) - start_of(internet, A) == 10


async def test_waits_between_requests_when_callers_run_at_once(internet: FakeInternet) -> None:
    crawler = internet.crawler()

    await asyncio.gather(fetch(crawler, A), fetch(crawler, B))

    assert abs(start_of(internet, B) - start_of(internet, A)) == 2


async def test_never_overlaps_requests_to_a_host(internet: FakeInternet) -> None:
    internet.add_page(A, Reply(body=b"x" * 5, piece_size=1, seconds_per_piece=1))
    crawler = internet.crawler()

    await asyncio.gather(fetch(crawler, A), fetch(crawler, B))

    assert start_of(internet, B) - start_of(internet, A) >= 5


async def test_does_not_make_one_host_wait_for_another(internet: FakeInternet) -> None:
    crawler = internet.crawler()

    await asyncio.gather(fetch(crawler, A), fetch(crawler, OTHER_HOST))

    assert start_of(internet, A) == start_of(internet, OTHER_HOST)


async def test_waits_before_following_a_redirect_on_the_same_host(internet: FakeInternet) -> None:
    internet.add_page(A, redirect("/b"))

    await fetch(internet.crawler(), A)

    assert start_of(internet, B) - start_of(internet, A) == 2


@pytest.mark.parametrize("status", [429, 503])
async def test_succeeds_on_the_third_try(internet: FakeInternet, status: int) -> None:
    internet.add_page(A, Reply(status), Reply(status), FOUND)

    page = await fetch(internet.crawler(), A)

    assert page.content == b"hello"
    assert gaps_between_requests(internet, A) == [2, 2]


async def test_retries_after_a_timeout(internet: FakeInternet) -> None:
    internet.add_page(A, Reply(body=b"x" * 2, piece_size=1, seconds_per_piece=20), FOUND)

    page = await fetch(internet.crawler(), A)

    assert page.content == b"hello"


@pytest.mark.parametrize("status", [429, 503])
async def test_gives_up_after_two_retries(internet: FakeInternet, status: int) -> None:
    internet.add_page(A, Reply(status))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.HTTP_ERROR
    assert failure.status == status
    assert len(internet.requested(A)) == 3


@pytest.mark.parametrize("status", [404, 500])
async def test_does_not_retry_other_errors(internet: FakeInternet, status: int) -> None:
    internet.add_page(A, Reply(status))

    await failure_of(internet.crawler(), A)

    assert len(internet.requested(A)) == 1


def busy(retry_after: str) -> Reply:
    return Reply(503, headers={**HTML, "Retry-After": retry_after})


async def test_waits_the_seconds_asked_for_before_retrying(internet: FakeInternet) -> None:
    internet.add_page(A, busy("60"), FOUND)

    await fetch(internet.crawler(), A)

    assert gaps_between_requests(internet, A) == [60]


async def test_waits_until_the_date_asked_for_before_retrying(internet: FakeInternet) -> None:
    now = internet.clock.now()
    assert now.isoformat() == "2026-12-26T12:00:00+00:00"
    internet.add_page(A, busy("Sat, 26 Dec 2026 12:00:45 GMT"), FOUND)

    await fetch(internet.crawler(), A)

    assert internet.requested(A)[1].started_at == 45


@pytest.mark.parametrize(
    "retry_after",
    ["soon", "", "-5", "Sat, 26 Dec 2026 11:00:00 GMT", f"Sat, 26 Dec 2026 12:00:30 +{'9' * 400}"],
    ids=["words", "empty", "negative", "past date", "absurd time zone"],
)
async def test_keeps_the_usual_gap_when_the_wait_asked_for_makes_no_sense(
    internet: FakeInternet, retry_after: str
) -> None:
    internet.add_page(A, busy(retry_after), FOUND)

    await fetch(internet.crawler(), A)

    assert gaps_between_requests(internet, A) == [2]


async def test_other_callers_also_wait_as_long_as_the_host_asked(internet: FakeInternet) -> None:
    internet.add_page(A, busy("30"), FOUND)
    crawler = internet.crawler()

    await asyncio.gather(fetch(crawler, A), fetch(crawler, B))

    assert start_of(internet, B) - start_of(internet, A) >= 30


@pytest.mark.parametrize(
    "retry_after",
    ["61", "Sat, 26 Dec 2026 13:00:00 GMT", "9" * 5000],
    ids=["seconds", "date", "absurd number"],
)
async def test_stops_at_once_when_asked_to_wait_over_a_minute(
    internet: FakeInternet, retry_after: str
) -> None:
    internet.add_page(A, busy(retry_after))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.HTTP_ERROR
    assert failure.retry_after_seconds is not None
    assert failure.retry_after_seconds > 60
    assert len(internet.requested(A)) == 1


ROBOTS = "https://news.example/robots.txt"


def robots(*lines: str) -> Reply:
    return Reply(body="\n".join(lines).encode(), headers={"Content-Type": "text/plain"})


async def test_never_requests_a_page_that_robots_txt_disallows(internet: FakeInternet) -> None:
    internet.add_page(ROBOTS, robots("User-agent: *", "Disallow: /a"))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.ROBOTS_DISALLOWED
    assert internet.requested(A) == []


async def test_never_follows_a_redirect_to_a_disallowed_page(internet: FakeInternet) -> None:
    internet.add_page(A, redirect(OTHER_HOST))
    internet.add_page("https://other.example/robots.txt", robots("User-agent: *", "Disallow: /a"))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.ROBOTS_DISALLOWED
    assert internet.requested(OTHER_HOST) == []


async def test_follows_rules_written_for_this_crawler(internet: FakeInternet) -> None:
    internet.add_page(
        ROBOTS,
        robots("User-agent: *", "Allow: /", "", "User-agent: news-feed-crawler", "Disallow: /"),
    )

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.ROBOTS_DISALLOWED


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/news/1", True),
        ("/news/1?print=1", False),
        ("/files/report.pdf", False),
        ("/files/report.pdf#page=2", False),
        ("/files/report.pdf.html", True),
        ("/private/1", False),
        ("/private/open/1", True),
    ],
)
async def test_understands_wildcards_and_prefers_the_longest_match(
    internet: FakeInternet, path: str, allowed: bool
) -> None:
    internet.add_page(
        ROBOTS,
        robots(
            "User-agent: *",
            "Disallow: /*?print=",
            "Disallow: /*.pdf$",
            "Allow: /private/open/",
            "Disallow: /private/",
        ),
    )
    url = f"https://news.example{path}"
    internet.add_page(url.partition("#")[0], FOUND)

    if allowed:
        assert (await fetch(internet.crawler(), url)).content == b"hello"
    else:
        assert (await failure_of(internet.crawler(), url)).kind == FailureKind.ROBOTS_DISALLOWED


@pytest.mark.parametrize("status", [401, 403, 404, 410])
async def test_allows_crawling_when_robots_txt_gives_a_4xx(
    internet: FakeInternet, status: int
) -> None:
    internet.add_page(ROBOTS, Reply(status))

    page = await fetch(internet.crawler(), A)

    assert page.content == b"hello"


@pytest.mark.parametrize("status", [500, 503])
async def test_skips_the_site_when_robots_txt_gives_a_5xx(
    internet: FakeInternet, status: int
) -> None:
    internet.add_page(ROBOTS, Reply(status))
    crawler = internet.crawler()

    failures = [await failure_of(crawler, A), await failure_of(crawler, B)]

    assert [failure.kind for failure in failures] == [FailureKind.UNREACHABLE] * 2
    assert {request.url for request in internet.requests} == {ROBOTS}


async def test_skips_the_site_when_robots_txt_never_arrives(internet: FakeInternet) -> None:
    internet.add_page(ROBOTS, Reply(body=b"xx", piece_size=1, seconds_per_piece=20))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.UNREACHABLE
    assert internet.requested(A) == []


async def test_stops_at_once_when_robots_txt_asks_for_a_wait_over_a_minute(
    internet: FakeInternet,
) -> None:
    internet.add_page(ROBOTS, Reply(429, headers={"Retry-After": "3600"}))

    failure = await failure_of(internet.crawler(), A)

    assert failure.retry_after_seconds == 3600
    assert len(internet.requests) == 1


async def test_refuses_robots_txt_that_redirects_to_an_internal_address(
    internet: FakeInternet,
) -> None:
    internet.add_page(ROBOTS, redirect("http://169.254.169.254/robots.txt"))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert {address for address, _ in internet.connections} == {"93.184.216.34"}


async def test_reads_robots_txt_through_a_redirect(internet: FakeInternet) -> None:
    internet.add_page(ROBOTS, redirect("https://other.example/rules.txt"))
    internet.add_page("https://other.example/rules.txt", robots("User-agent: *", "Disallow: /a"))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.ROBOTS_DISALLOWED


@pytest.mark.parametrize(("crawl_delay", "gap"), [("5", 5), ("60", 60), ("1", 2), ("soon", 2)])
async def test_lengthens_the_gap_to_the_crawl_delay_when_it_is_longer(
    internet: FakeInternet, crawl_delay: str, gap: float
) -> None:
    internet.add_page(ROBOTS, robots("User-agent: *", f"Crawl-delay: {crawl_delay}"))
    crawler = internet.crawler()

    await fetch(crawler, A)
    await fetch(crawler, B)

    assert start_of(internet, B) - start_of(internet, A) == gap


async def test_treats_a_crawl_delay_over_a_minute_as_a_refusal(internet: FakeInternet) -> None:
    internet.add_page(ROBOTS, robots("User-agent: *", "Crawl-delay: 61"))

    failure = await failure_of(internet.crawler(), A)

    assert failure.kind == FailureKind.ROBOTS_DISALLOWED
    assert internet.requested(A) == []


async def test_asks_for_robots_txt_once_when_callers_run_at_once(internet: FakeInternet) -> None:
    crawler = internet.crawler()

    await asyncio.gather(fetch(crawler, A), fetch(crawler, B))

    assert len(internet.requested(ROBOTS)) == 1


@pytest.mark.parametrize(("minutes", "requests"), [(9, 1), (11, 2)])
async def test_asks_for_robots_txt_again_after_ten_minutes(
    internet: FakeInternet, minutes: int, requests: int
) -> None:
    crawler = internet.crawler()

    await fetch(crawler, A)
    await internet.clock.sleep(minutes * 60)
    await fetch(crawler, B)

    assert len(internet.requested(ROBOTS)) == requests
