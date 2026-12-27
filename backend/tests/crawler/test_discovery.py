import pytest

from crawler.fake_internet import HTML, FakeInternet, Reply, redirect
from crawler.feed_documents import atom, item, news, news_sitemap, rss, sitemap_index
from news_feed.crawler import Candidate, CrawlError, FailureKind

SITE = "https://www.news.example"
HOME = f"{SITE}/"
COMMON_FEEDS = [
    f"{SITE}{path}"
    for path in ("/feed", "/rss", "/rss.xml", "/feed.xml", "/atom.xml", "/index.xml")
]
COMMON_SITEMAPS = [f"{SITE}/sitemap.xml", f"{SITE}/news-sitemap.xml"]
XML = {"Content-Type": "application/xml"}
FEED = Reply(body=rss(item("<title>Flood</title>")).encode(), headers=XML)
SITEMAP = Reply(body=news_sitemap(news("Flood")).encode(), headers=XML)
ASKS_FOR_A_LONG_WAIT = Reply(429, headers={"Retry-After": "3600"})


@pytest.fixture
def internet() -> FakeInternet:
    internet = FakeInternet()
    internet.add_site("www.news.example")
    internet.add_page(HOME, Reply(body=b"<p>Welcome</p>"))
    return internet


def advertise(*links: str) -> Reply:
    return Reply(body=f"<html><head>{''.join(links)}</head></html>".encode())


def feed_link(address: str, media_type: str = "application/rss+xml") -> str:
    return f'<link rel="alternate" type="{media_type}" href="{address}">'


def robots(*sitemaps: str) -> Reply:
    return Reply(body="\n".join(f"Sitemap: {address}" for address in sitemaps).encode())


async def discovered(internet: FakeInternet, url: str = HOME) -> list[str]:
    return [candidate.url for candidate in await internet.crawler().discover(url)]


async def failure_of(internet: FakeInternet, url: str = HOME) -> CrawlError:
    with pytest.raises(CrawlError) as failure:
        await internet.crawler().discover(url)
    return failure.value


@pytest.mark.parametrize("reply", [FEED, SITEMAP])
async def test_finds_the_given_address_when_it_lists_articles(
    internet: FakeInternet, reply: Reply
) -> None:
    internet.add_page(f"{SITE}/given", reply)

    assert await internet.crawler().discover(f"{SITE}/given") == [Candidate(f"{SITE}/given")]


async def test_finds_the_feeds_a_page_advertises(internet: FakeInternet) -> None:
    internet.add_page(
        HOME,
        advertise(
            feed_link("/news.rss"),
            feed_link(f"{SITE}/news.atom", "Application/Atom+XML; charset=utf-8"),
        ),
    )
    internet.add_page(f"{SITE}/news.rss", FEED)
    entry = f'<entry><title>Flood</title><link href="{SITE}/a/1"/></entry>'
    internet.add_page(f"{SITE}/news.atom", Reply(body=atom(entry).encode(), headers=XML))

    assert await discovered(internet) == [f"{SITE}/news.rss", f"{SITE}/news.atom"]


async def test_finds_an_advertised_feed_on_another_host(internet: FakeInternet) -> None:
    internet.add_site("feeds.example", addresses=("93.184.216.35",))
    internet.add_page(HOME, advertise(feed_link("https://feeds.example/news")))
    internet.add_page("https://feeds.example/news", FEED)

    assert await discovered(internet) == ["https://feeds.example/news"]


async def test_an_advertised_feed_with_a_malformed_host_name_is_skipped(
    internet: FakeInternet,
) -> None:
    internet.add_page(HOME, advertise(feed_link("http://a..example/feed")))
    internet.add_page(f"{SITE}/feed", FEED)

    assert await discovered(internet) == [f"{SITE}/feed"]


async def test_advertised_feeds_follow_the_base_address_of_the_page(
    internet: FakeInternet,
) -> None:
    internet.add_page(HOME, advertise('<base href="/thai/">', feed_link("news.rss")))
    internet.add_page(f"{SITE}/thai/news.rss", FEED)

    assert await discovered(internet) == [f"{SITE}/thai/news.rss"]


async def test_ignores_alternate_links_that_are_not_feeds(internet: FakeInternet) -> None:
    internet.add_page(HOME, advertise(feed_link("/en", "text/html"), feed_link("mailto:a@b.c")))

    assert await discovered(internet) == []
    assert internet.requested(f"{SITE}/en") == []


async def test_tries_at_most_ten_advertised_feeds(internet: FakeInternet) -> None:
    addresses = [f"{SITE}/{number}.rss" for number in range(12)]
    internet.add_page(HOME, advertise(*map(feed_link, addresses)))
    for address in addresses:
        internet.add_page(address, FEED)

    assert await discovered(internet) == addresses[:10]


@pytest.mark.parametrize("address", COMMON_FEEDS)
async def test_finds_a_feed_at_each_common_address(internet: FakeInternet, address: str) -> None:
    internet.add_page(address, FEED)

    assert await discovered(internet) == [address]


async def test_finds_the_sitemaps_listed_in_robots_txt(internet: FakeInternet) -> None:
    internet.add_page(f"{SITE}/robots.txt", robots(f"{SITE}/a.xml", "/b.xml"))
    internet.add_page(f"{SITE}/a.xml", SITEMAP)
    internet.add_page(f"{SITE}/b.xml", SITEMAP)

    assert await discovered(internet) == [f"{SITE}/a.xml", f"{SITE}/b.xml"]
    assert len(internet.requested(f"{SITE}/robots.txt")) == 1


async def test_tries_at_most_ten_sitemaps_listed_in_robots_txt(internet: FakeInternet) -> None:
    addresses = [f"{SITE}/{number}.xml" for number in range(12)]
    internet.add_page(f"{SITE}/robots.txt", robots(*addresses))
    for address in addresses:
        internet.add_page(address, SITEMAP)

    assert await discovered(internet) == addresses[:10]


@pytest.mark.parametrize("address", COMMON_SITEMAPS)
async def test_finds_a_sitemap_at_each_common_address(internet: FakeInternet, address: str) -> None:
    internet.add_page(address, SITEMAP)

    assert await discovered(internet) == [address]


async def test_finds_a_sitemap_index_that_leads_to_articles(internet: FakeInternet) -> None:
    index = sitemap_index(f"<sitemap><loc>{SITE}/today.xml</loc></sitemap>")
    internet.add_page(f"{SITE}/sitemap.xml", Reply(body=index.encode(), headers=XML))
    internet.add_page(f"{SITE}/today.xml", SITEMAP)

    assert await discovered(internet) == [f"{SITE}/sitemap.xml"]


async def test_returns_candidates_in_the_order_they_are_tried(internet: FakeInternet) -> None:
    listed = f"{SITE}/listed.xml"
    internet.add_page(HOME, advertise(feed_link("/advertised")))
    internet.add_page(f"{SITE}/robots.txt", robots(listed))
    for address in (f"{SITE}/advertised", *COMMON_FEEDS):
        internet.add_page(address, FEED)
    for address in (listed, *COMMON_SITEMAPS):
        internet.add_page(address, SITEMAP)

    assert await discovered(internet) == [
        f"{SITE}/advertised",
        *COMMON_FEEDS,
        listed,
        *COMMON_SITEMAPS,
    ]


async def test_keeps_searching_when_the_given_address_is_a_feed(internet: FakeInternet) -> None:
    given = f"{SITE}/given"
    internet.add_page(given, Reply(body=FEED.body, headers=HTML))
    internet.add_page(f"{SITE}/feed", FEED)

    assert await discovered(internet, given) == [given, f"{SITE}/feed"]


async def test_an_address_found_in_several_ways_is_tried_and_returned_once(
    internet: FakeInternet,
) -> None:
    internet.add_page(HOME, advertise(feed_link("/feed"), feed_link("/feed")))
    internet.add_page(f"{SITE}/feed", FEED)
    internet.add_page(f"{SITE}/robots.txt", robots(COMMON_SITEMAPS[0]))
    internet.add_page(COMMON_SITEMAPS[0], SITEMAP)

    assert await discovered(internet) == [f"{SITE}/feed", COMMON_SITEMAPS[0]]
    assert len(internet.requested(f"{SITE}/feed")) == 1
    assert len(internet.requested(COMMON_SITEMAPS[0])) == 1


async def test_addresses_that_redirect_to_the_same_feed_are_returned_once(
    internet: FakeInternet,
) -> None:
    internet.add_page(f"{SITE}/feed", redirect("/feed/"))
    internet.add_page(f"{SITE}/rss", redirect("/feed/"))
    internet.add_page(f"{SITE}/feed/", FEED)

    assert await discovered(internet) == [f"{SITE}/feed/"]


async def test_searches_the_site_the_given_address_redirects_to(internet: FakeInternet) -> None:
    internet.add_site("news.example", addresses=("93.184.216.35",))
    internet.add_page("https://news.example/", redirect(HOME))
    internet.add_page(f"{SITE}/feed", FEED)

    assert await discovered(internet, "https://news.example/") == [f"{SITE}/feed"]


async def test_searches_from_the_root_of_the_site(internet: FakeInternet) -> None:
    internet.add_page(f"{SITE}/thai/politics", Reply(body=b"<p>Politics</p>"))
    internet.add_page(f"{SITE}/feed", FEED)

    assert await discovered(internet, f"{SITE}/thai/politics") == [f"{SITE}/feed"]


@pytest.mark.parametrize(
    "useless",
    [
        Reply(body=rss().encode(), headers=XML),
        Reply(body=news_sitemap().encode(), headers=XML),
        Reply(body=b"<html><a href='/a/1'>Flood</a></html>", headers=HTML),
        Reply(500),
        redirect("http://127.0.0.1/"),
    ],
    ids=["empty feed", "empty sitemap", "web page", "server error", "blocked address"],
)
async def test_a_useless_answer_at_a_guessed_address_does_not_stop_the_search(
    internet: FakeInternet, useless: Reply
) -> None:
    internet.add_page(f"{SITE}/feed", useless)
    internet.add_page(f"{SITE}/rss", FEED)

    assert await discovered(internet) == [f"{SITE}/rss"]


async def test_a_guessed_address_that_robots_txt_disallows_is_skipped(
    internet: FakeInternet,
) -> None:
    internet.add_page(f"{SITE}/robots.txt", Reply(body=b"User-agent: *\nDisallow: /feed"))
    internet.add_page(f"{SITE}/feed", FEED)
    internet.add_page(f"{SITE}/rss", FEED)

    assert await discovered(internet) == [f"{SITE}/rss"]
    assert internet.requested(f"{SITE}/feed") == []


async def test_returns_nothing_when_the_site_offers_nothing(internet: FakeInternet) -> None:
    assert await discovered(internet) == []


async def test_keeps_what_it_found_when_the_site_asks_for_a_long_wait(
    internet: FakeInternet,
) -> None:
    internet.add_page(f"{SITE}/feed", FEED)
    internet.add_page(f"{SITE}/rss", ASKS_FOR_A_LONG_WAIT)

    assert await discovered(internet) == [f"{SITE}/feed"]
    assert internet.requests[-1].url == f"{SITE}/rss"


async def test_reports_a_long_wait_when_it_found_nothing_before(internet: FakeInternet) -> None:
    internet.add_page(f"{SITE}/feed", ASKS_FOR_A_LONG_WAIT)

    failure = await failure_of(internet)

    assert (failure.kind, failure.retry_after_seconds) == (FailureKind.HTTP_ERROR, 3600)
    assert internet.requests[-1].url == f"{SITE}/feed"


async def test_a_long_wait_on_another_host_does_not_stop_the_search(
    internet: FakeInternet,
) -> None:
    internet.add_site("feeds.example", addresses=("93.184.216.35",))
    internet.add_page(HOME, advertise(feed_link("https://feeds.example/news")))
    internet.add_page("https://feeds.example/news", ASKS_FOR_A_LONG_WAIT)
    internet.add_page(f"{SITE}/feed", FEED)

    assert await discovered(internet) == [f"{SITE}/feed"]


async def test_a_long_wait_after_a_redirect_stops_only_the_host_that_asked(
    internet: FakeInternet,
) -> None:
    internet.add_site("feeds.example", addresses=("93.184.216.35",))
    internet.add_page(f"{SITE}/feed", redirect("https://feeds.example/news"))
    internet.add_page("https://feeds.example/news", ASKS_FOR_A_LONG_WAIT)
    internet.add_page(f"{SITE}/rss", redirect("https://feeds.example/other"))
    internet.add_page("https://feeds.example/other", FEED)
    internet.add_page(f"{SITE}/rss.xml", FEED)

    assert await discovered(internet) == [f"{SITE}/rss.xml"]
    assert internet.requested("https://feeds.example/other") == []


async def test_a_long_wait_for_a_redirected_robots_txt_stops_only_the_host_that_asked(
    internet: FakeInternet,
) -> None:
    internet.add_site("feeds.example", addresses=("93.184.216.35",))
    internet.add_site("limits.example", addresses=("93.184.216.36",))
    internet.add_page(
        HOME,
        advertise(
            feed_link("https://feeds.example/news"), feed_link("https://limits.example/news")
        ),
    )
    internet.add_page(
        "https://feeds.example/robots.txt", redirect("https://limits.example/robots.txt")
    )
    internet.add_page(
        "https://limits.example/robots.txt", Reply(503, headers={"Retry-After": "3600"})
    )
    internet.add_page(f"{SITE}/feed", FEED)

    assert await discovered(internet) == [f"{SITE}/feed"]
    assert len(internet.requested("https://limits.example/robots.txt")) == 1


@pytest.mark.parametrize(
    ("url", "kind"),
    [
        ("http://127.0.0.1/", FailureKind.BLOCKED_ADDRESS),
        ("https://unknown.example/", FailureKind.UNREACHABLE),
        (f"{SITE}/missing", FailureKind.HTTP_ERROR),
    ],
)
async def test_fails_when_the_given_address_cannot_be_fetched(
    internet: FakeInternet, url: str, kind: FailureKind
) -> None:
    internet.add_page(f"{SITE}/feed", FEED)

    assert (await failure_of(internet, url)).kind == kind
