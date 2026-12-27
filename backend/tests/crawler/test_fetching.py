import gzip

import pytest

from crawler.fake_internet import HTML, FakeInternet, Reply, redirect
from news_feed.crawler import ArticleLink, CrawlError, FailureKind

INTERNAL_ADDRESSES = {
    "private 10/8": "10.0.0.1",
    "private 172.16/12": "172.16.0.1",
    "private 192.168/16": "192.168.1.1",
    "loopback": "127.0.0.1",
    "unspecified": "0.0.0.0",
    "link-local": "169.254.169.254",
    "shared": "100.64.0.1",
    "multicast": "224.0.0.1",
    "reserved": "240.0.0.1",
    "broadcast": "255.255.255.255",
    "documentation": "192.0.2.1",
    "benchmarking": "198.18.0.1",
    "6to4 relay": "192.88.99.1",
    "IPv6 loopback": "::1",
    "IPv6 unspecified": "::",
    "IPv6 link-local": "fe80::1",
    "IPv6 link-local with zone": "fe80::1%eth0",
    "IPv6 site-local": "fec0::1",
    "IPv6 unique local": "fc00::1",
    "IPv6 multicast": "ff0e::1",
    "IPv4-mapped": "::ffff:127.0.0.1",
    "IPv4-mapped public": "::ffff:8.8.8.8",
    "IPv4-compatible": "::127.0.0.1",
    "NAT64": "64:ff9b::7f00:1",
    "NAT64 local use": "64:ff9b:1::7f00:1",
    "6to4": "2002:7f00:1::",
    "6to4 public": "2002:808:808::1",
    "Teredo": "2001:0:7f00:1::",
    "Teredo public": "2001:0:808:808::1",
}

each_internal_address = pytest.mark.parametrize(
    "address", INTERNAL_ADDRESSES.values(), ids=INTERNAL_ADDRESSES.keys()
)


@pytest.fixture
def internet() -> FakeInternet:
    internet = FakeInternet()
    internet.add_site("news.example")
    return internet


async def failure_of(internet: FakeInternet, url: str) -> CrawlError:
    with pytest.raises(CrawlError) as failure:
        await internet.crawler().fetch_article(ArticleLink(url))
    return failure.value


async def test_returns_the_page_at_a_link(internet: FakeInternet) -> None:
    internet.add_page("https://news.example/a?id=1", Reply(body=b"<h1>Hello</h1>"))
    link = ArticleLink("https://news.example/a?id=1")

    page = await internet.crawler().fetch_article(link)

    assert page.link == link
    assert page.url == "https://news.example/a?id=1"
    assert page.content == b"<h1>Hello</h1>"


async def test_follows_a_relative_redirect_and_reports_the_final_url(
    internet: FakeInternet,
) -> None:
    internet.add_page("https://news.example/old", redirect("/new"))
    internet.add_page("https://news.example/new", Reply(body=b"moved"))

    page = await internet.crawler().fetch_article(ArticleLink("https://news.example/old"))

    assert page.url == "https://news.example/new"
    assert page.content == b"moved"


@each_internal_address
async def test_refuses_a_name_that_leads_to_an_internal_address(
    internet: FakeInternet, address: str
) -> None:
    internet.add_site("inside.example", addresses=(address,))

    failure = await failure_of(internet, "http://inside.example/")

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert internet.connections == []


@each_internal_address
async def test_refuses_a_redirect_that_leads_to_an_internal_address(
    internet: FakeInternet, address: str
) -> None:
    internet.add_site("inside.example", addresses=(address,))
    internet.add_page("http://news.example/a", redirect("http://inside.example/"))

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert {connected for connected, _ in internet.connections} == {"93.184.216.34"}


@pytest.mark.parametrize("host", ["127.0.0.1", "[::1]", "[::ffff:127.0.0.1]"])
async def test_refuses_an_internal_address_written_in_the_url(
    internet: FakeInternet, host: str
) -> None:
    failure = await failure_of(internet, f"http://{host}/")

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert internet.connections == []


async def test_refuses_a_name_when_any_of_its_addresses_is_internal(
    internet: FakeInternet,
) -> None:
    internet.add_site("mixed.example", addresses=("93.184.216.34", "10.0.0.1"))

    failure = await failure_of(internet, "http://mixed.example/")

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert internet.connections == []


async def test_connects_to_the_checked_address_and_asks_for_the_host_name(
    internet: FakeInternet,
) -> None:
    internet.add_site("two.example", addresses=("2606:4700::1111",))
    internet.add_page("https://two.example/", Reply(body=b"hello"))

    page = await internet.crawler().fetch_article(ArticleLink("https://two.example/"))

    assert page.content == b"hello"
    assert set(internet.connections) == {("2606:4700::1111", 443)}


async def test_refuses_a_certificate_for_another_host_name(internet: FakeInternet) -> None:
    internet.add_site("shop.example", certificate_name="other.example")
    internet.add_page("https://shop.example/", Reply(body=b"hello"))

    failure = await failure_of(internet, "https://shop.example/")

    assert failure.kind == FailureKind.UNREACHABLE
    assert internet.requests == []


@pytest.mark.parametrize(
    "url",
    [
        "ftp://news.example/a",
        "file:///etc/passwd",
        "news.example/a",
        "http:///a",
        "http://news.example:8080/a",
        "https://news.example:22/a",
        "http://news.example:99999999/a",
    ],
)
async def test_refuses_other_schemes_and_ports(internet: FakeInternet, url: str) -> None:
    failure = await failure_of(internet, url)

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert internet.connections == []


@pytest.mark.parametrize("location", ["ftp://news.example/a", "http://news.example:8080/a"])
async def test_refuses_a_redirect_to_another_scheme_or_port(
    internet: FakeInternet, location: str
) -> None:
    internet.add_page("http://news.example/a", redirect(location))

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.BLOCKED_ADDRESS


async def test_follows_five_redirects(internet: FakeInternet) -> None:
    for step in range(5):
        internet.add_page(f"http://news.example/{step}", redirect(f"/{step + 1}"))
    internet.add_page("http://news.example/5", Reply(body=b"arrived"))

    page = await internet.crawler().fetch_article(ArticleLink("http://news.example/0"))

    assert page.content == b"arrived"


async def test_refuses_a_sixth_redirect(internet: FakeInternet) -> None:
    for step in range(6):
        internet.add_page(f"http://news.example/{step}", redirect(f"/{step + 1}"))
    internet.add_page("http://news.example/6", Reply(body=b"arrived"))

    failure = await failure_of(internet, "http://news.example/0")

    assert failure.kind == FailureKind.HTTP_ERROR
    assert internet.requested("http://news.example/6") == []


async def test_ignores_proxy_settings_from_the_environment(
    internet: FakeInternet, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.setenv(name, "http://proxy.example:3128")
    internet.add_page("https://news.example/a", Reply(body=b"direct"))

    page = await internet.crawler().fetch_article(ArticleLink("https://news.example/a"))

    assert page.content == b"direct"
    assert set(internet.connections) == {("93.184.216.34", 443)}


async def test_identifies_itself_as_a_crawler(internet: FakeInternet) -> None:
    internet.add_page("http://news.example/a", Reply(body=b"hello"))

    await internet.crawler().fetch_article(ArticleLink("http://news.example/a"))

    (request,) = internet.requested("http://news.example/a")
    assert request.headers["user-agent"] == "news-feed-crawler/0.1"


FIVE_MEGABYTES = 5 * 1024 * 1024
GZIPPED = {**HTML, "Content-Encoding": "gzip"}


async def test_accepts_a_page_of_exactly_five_megabytes(internet: FakeInternet) -> None:
    internet.add_page("http://news.example/a", Reply(body=b"x" * FIVE_MEGABYTES))

    page = await internet.crawler().fetch_article(ArticleLink("http://news.example/a"))

    assert len(page.content) == FIVE_MEGABYTES


async def test_stops_reading_a_page_over_five_megabytes(internet: FakeInternet) -> None:
    internet.add_page("http://news.example/a", Reply(body=b"x" * 4 * FIVE_MEGABYTES))

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.TOO_LARGE
    assert internet.bytes_sent < 1.1 * FIVE_MEGABYTES


async def test_stops_a_small_compressed_page_that_expands_past_five_megabytes(
    internet: FakeInternet,
) -> None:
    bomb = gzip.compress(b"x" * (FIVE_MEGABYTES + 1))
    internet.add_page("http://news.example/a", Reply(body=bomb, headers=GZIPPED))

    failure = await failure_of(internet, "http://news.example/a")

    assert len(bomb) < 10_000
    assert failure.kind == FailureKind.TOO_LARGE


async def test_reads_a_compressed_page(internet: FakeInternet) -> None:
    body = gzip.compress(b"<h1>Hello</h1>")
    internet.add_page("http://news.example/a", Reply(body=body, headers=GZIPPED, piece_size=5))

    page = await internet.crawler().fetch_article(ArticleLink("http://news.example/a"))

    assert page.content == b"<h1>Hello</h1>"


@pytest.mark.parametrize(
    ("body", "encoding"),
    [
        (b"not compressed", "gzip"),
        (gzip.compress(b"<h1>Hello</h1>")[:-10], "gzip"),
        (gzip.compress(gzip.compress(b"<h1>Hello</h1>")), "gzip, gzip"),
        (b"unknown", "br"),
    ],
    ids=["corrupt", "cut short", "compressed twice", "not asked for"],
)
async def test_reports_a_page_it_cannot_decompress(
    internet: FakeInternet, body: bytes, encoding: str
) -> None:
    headers = {**HTML, "Content-Encoding": encoding}
    internet.add_page("http://news.example/a", Reply(body=body, headers=headers))

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.NOT_PARSEABLE


async def test_stops_a_page_that_drips_for_over_fifteen_seconds(internet: FakeInternet) -> None:
    drip = Reply(body=b"x" * 100, piece_size=1, seconds_per_piece=1)
    internet.add_page("http://news.example/a", drip)

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.TIMEOUT
    first, second, *_ = internet.requested("http://news.example/a")
    assert second.started_at - first.started_at == 15


async def test_accepts_a_slow_page_that_finishes_in_time(internet: FakeInternet) -> None:
    slow = Reply(body=b"x" * 10, piece_size=1, seconds_per_piece=1)
    internet.add_page("http://news.example/a", slow)

    page = await internet.crawler().fetch_article(ArticleLink("http://news.example/a"))

    assert page.content == b"x" * 10


async def test_reports_a_name_that_does_not_exist(internet: FakeInternet) -> None:
    failure = await failure_of(internet, "http://missing.example/")

    assert failure.kind == FailureKind.UNREACHABLE


async def test_reports_a_refused_connection(internet: FakeInternet) -> None:
    internet.refusing_addresses.add("93.184.216.34")

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.UNREACHABLE


@pytest.mark.parametrize("problem", ["refusing_addresses", "silent_addresses"])
async def test_tries_the_next_address_when_one_does_not_answer(
    internet: FakeInternet, problem: str
) -> None:
    internet.add_site("two.example", addresses=("93.184.216.35", "93.184.216.36"))
    internet.add_page("http://two.example/", Reply(body=b"hello"))
    getattr(internet, problem).add("93.184.216.35")

    page = await internet.crawler().fetch_article(ArticleLink("http://two.example/"))

    assert page.content == b"hello"


@pytest.mark.parametrize("status", [401, 403, 404, 410, 500, 502])
async def test_reports_an_error_status(internet: FakeInternet, status: int) -> None:
    internet.add_page("http://news.example/a", Reply(status, body=b"sorry"))

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.HTTP_ERROR
    assert failure.status == status


async def test_reports_an_image_instead_of_a_page(internet: FakeInternet) -> None:
    image = Reply(body=b"\x89PNG", headers={"Content-Type": "image/png"})
    internet.add_page("http://news.example/a", image)

    failure = await failure_of(internet, "http://news.example/a")

    assert failure.kind == FailureKind.NOT_PARSEABLE


@pytest.mark.parametrize("headers", [{}, {"Content-Type": "application/xhtml+xml"}])
async def test_accepts_xhtml_and_pages_without_a_content_type(
    internet: FakeInternet, headers: dict[str, str]
) -> None:
    internet.add_page("http://news.example/a", Reply(body=b"hello", headers=headers))

    page = await internet.crawler().fetch_article(ArticleLink("http://news.example/a"))

    assert page.content == b"hello"


@pytest.mark.parametrize(
    "url",
    ["http://xn--a/", "http://a..example/", f"http://{'a' * 64}.example/"],
    ids=["invalid punycode", "empty label", "label over 63 characters"],
)
async def test_refuses_a_malformed_host_name(internet: FakeInternet, url: str) -> None:
    failure = await failure_of(internet, url)

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
    assert internet.connections == []


@pytest.mark.parametrize("location", ["http://xn--a/", "https://://::1]/a"])
async def test_refuses_a_redirect_to_a_malformed_address(
    internet: FakeInternet, location: str
) -> None:
    internet.add_page("https://news.example/a", redirect(location))

    failure = await failure_of(internet, "https://news.example/a")

    assert failure.kind == FailureKind.BLOCKED_ADDRESS
