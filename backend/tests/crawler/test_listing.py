import gzip
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from crawler.article_pages import meta
from crawler.fake_internet import FakeInternet, Reply, redirect
from crawler.feed_documents import (
    ARTICLE_URL,
    atom,
    item,
    news,
    news_sitemap,
    rss,
    sitemap_index,
)
from news_feed.crawler import (
    ArticleLink,
    ArticleTime,
    BuiltInField,
    Candidate,
    CrawlError,
    Extracted,
    ExtractedArticle,
    FailureKind,
    FieldRule,
    FieldSource,
    InvalidRuleError,
    SourceRules,
)

FEED_URL = "https://www.news.example/news/feed"
FEED = FieldSource.FEED
META = FieldSource.META
SITEMAP = FieldSource.SITEMAP
FIVE_MEGABYTES = 5 * 1024 * 1024


def internet_with_feed(feed: str | bytes, content_type: str = "application/xml") -> FakeInternet:
    internet = FakeInternet()
    internet.add_site("www.news.example")
    body = feed.encode() if isinstance(feed, str) else feed
    internet.add_page(FEED_URL, Reply(body=body, headers={"Content-Type": content_type}))
    return internet


async def list_feed(
    feed: str | bytes, content_type: str = "application/xml", rules: SourceRules | None = None
) -> list[ArticleLink]:
    crawler = internet_with_feed(feed, content_type).crawler()
    return await crawler.list_articles(Candidate(FEED_URL), rules or SourceRules())


async def listed_urls(feed: str) -> list[str]:
    return [link.url for link in await list_feed(feed)]


async def extract_listed(
    feed: str | bytes,
    page: str = "<p>Too short</p>",
    content_type: str = "application/xml",
    rules: SourceRules | None = None,
) -> ExtractedArticle:
    """List the feed, then fetch and extract its first article."""
    rules = rules or SourceRules()
    internet = internet_with_feed(feed, content_type)
    internet.add_page(ARTICLE_URL, Reply(body=page.encode()))
    crawler = internet.crawler()
    links = await crawler.list_articles(Candidate(FEED_URL), rules)
    return crawler.extract(await crawler.fetch_article(links[0]), rules)


async def test_lists_rss_articles_with_the_metadata_of_the_feed() -> None:
    links = await list_feed(
        rss(
            item(
                "<title>Flood</title>",
                "<description>The river rose.</description>",
                "<pubDate>Sat, 26 Dec 2026 14:30:00 +0700</pubDate>",
                "<dc:creator>Somchai</dc:creator>",
                "<category>river</category><category>rain</category>",
                '<enclosure url="/flood.jpg" type="image/jpeg" length="1"/>',
            ),
            item("<title>Drought</title>", link="https://www.news.example/a/2"),
        )
    )

    assert links == [
        ArticleLink(
            ARTICLE_URL,
            {
                BuiltInField.TITLE: Extracted(("Flood",), FEED),
                BuiltInField.EXCERPT: Extracted(("The river rose.",), FEED),
                BuiltInField.PUBLISHED_AT: Extracted(("Sat, 26 Dec 2026 14:30:00 +0700",), FEED),
                BuiltInField.AUTHOR: Extracted(("Somchai",), FEED),
                BuiltInField.TAGS: Extracted(("river", "rain"), FEED),
                BuiltInField.IMAGE_URL: Extracted(("https://www.news.example/flood.jpg",), FEED),
            },
        ),
        ArticleLink(
            "https://www.news.example/a/2",
            {BuiltInField.TITLE: Extracted(("Drought",), FEED)},
        ),
    ]


async def test_lists_atom_articles_with_the_metadata_of_the_feed() -> None:
    links = await list_feed(
        atom(
            "<entry><title>Flood</title>",
            '<link rel="self" href="https://www.news.example/a/1.atom"/>',
            f'<link rel="alternate" href="{ARTICLE_URL}"/>',
            "<summary>The river rose.</summary>",
            "<published>2026-12-26T14:30:00Z</published><updated>2026-12-27</updated>",
            "<author><name>Somchai</name></author><author><name>Malee</name></author>",
            '<category term="river"/></entry>',
        )
    )

    assert links == [
        ArticleLink(
            ARTICLE_URL,
            {
                BuiltInField.TITLE: Extracted(("Flood",), FEED),
                BuiltInField.EXCERPT: Extracted(("The river rose.",), FEED),
                BuiltInField.PUBLISHED_AT: Extracted(("2026-12-26T14:30:00Z",), FEED),
                BuiltInField.UPDATED_AT: Extracted(("2026-12-27",), FEED),
                BuiltInField.AUTHOR: Extracted(("Somchai", "Malee"), FEED),
                BuiltInField.TAGS: Extracted(("river",), FEED),
            },
        )
    ]


async def test_relative_links_become_absolute() -> None:
    assert await listed_urls(rss(item(link="/a/1"), item(link="2"), item(link="?p=3"))) == [
        "https://www.news.example/a/1",
        "https://www.news.example/news/2",
        "https://www.news.example/news/feed?p=3",
    ]


async def test_relative_links_follow_the_base_address_given_in_the_feed() -> None:
    entry = '<entry xml:base="https://www.news.example/politics/"><link href="1"/></entry>'

    assert await listed_urls(atom(entry)) == ["https://www.news.example/politics/1"]


async def test_relative_links_start_from_the_address_a_feed_redirects_to() -> None:
    internet = internet_with_feed(b"")
    internet.add_page(FEED_URL, Reply(302, headers={"Location": "/moved/feed"}))
    internet.add_page(
        "https://www.news.example/moved/feed", Reply(body=rss(item(link="1")).encode())
    )

    links = await internet.crawler().list_articles(Candidate(FEED_URL), SourceRules())

    assert [link.url for link in links] == ["https://www.news.example/moved/1"]


async def test_a_repeated_link_is_listed_once_with_its_first_metadata() -> None:
    links = await list_feed(
        rss(item("<title>First</title>"), item("<title>Second</title>", link="/a/1"))
    )

    assert links == [
        ArticleLink(ARTICLE_URL, {BuiltInField.TITLE: Extracted(("First",), FEED)}),
    ]


async def test_a_permanent_identifier_is_used_when_an_entry_has_no_link() -> None:
    assert await listed_urls(rss(f"<item><guid>{ARTICLE_URL}</guid></item>")) == [ARTICLE_URL]


@pytest.mark.parametrize(
    "unusable",
    [
        "<item><title>No link</title></item>",
        '<item><guid isPermaLink="false">1234</guid></item>',
        item(link=""),
        item(link="javascript:alert(1)"),
        item(link="mailto:editor@news.example"),
        item(link="file:///etc/passwd"),
        item(link="https://www.news.example:port/"),
        item(link="https://://::1]/a"),
    ],
)
async def test_an_entry_without_a_usable_link_is_skipped(unusable: str) -> None:
    assert await listed_urls(rss(unusable, item())) == [ARTICLE_URL]


async def test_a_feed_without_articles_lists_nothing() -> None:
    assert await list_feed(rss()) == []


async def test_feed_values_fill_every_field_the_page_lacks() -> None:
    article = await extract_listed(
        rss(
            item(
                "<title>Flood</title><description>The river rose.</description>",
                "<pubDate>Sat, 26 Dec 2026 14:30:00 +0700</pubDate>",
                "<dc:creator>Somchai</dc:creator><dc:creator>Malee</dc:creator>",
                "<category>river, rain</category><category>river</category>",
                '<media:content url="/flood.jpg" medium="image"/>',
            )
        )
    )

    assert article.title == Extracted("Flood", FEED)
    assert article.excerpt == Extracted("The river rose.", FEED)
    assert article.published_at == Extracted(
        ArticleTime(datetime(2026, 12, 26, 7, 30, tzinfo=UTC), is_date_only=False), FEED
    )
    assert article.author == Extracted("Somchai, Malee", FEED)
    assert article.tags == Extracted(("river", "rain"), FEED)
    assert article.image_url == Extracted("https://www.news.example/flood.jpg", FEED)


async def test_the_update_time_can_come_from_the_feed() -> None:
    article = await extract_listed(
        atom(
            f'<entry><title>Flood</title><link href="{ARTICLE_URL}"/>',
            "<updated>2026-12-26T14:30:00Z</updated></entry>",
        )
    )

    assert article.published_at is None
    assert article.updated_at == Extracted(
        ArticleTime(datetime(2026, 12, 26, 14, 30, tzinfo=UTC), is_date_only=False), FEED
    )


async def test_page_metadata_wins_over_the_feed() -> None:
    article = await extract_listed(
        rss(item("<title>From feed</title><description>From feed</description>")),
        page=meta("og:title", "From meta") + meta("og:description", "Summary from meta"),
    )

    assert article.title == Extracted("From meta", META)
    assert article.excerpt == Extracted("Summary from meta", META)


async def test_the_feed_wins_over_the_visible_heading_and_paragraph() -> None:
    article = await extract_listed(
        rss(item("<title>From feed</title><description>Summary from feed</description>")),
        page="<h1>Heading</h1><p>The river rose by two metres overnight, officials said.</p>",
    )

    assert article.title == Extracted("From feed", FEED)
    assert article.excerpt == Extracted("Summary from feed", FEED)


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("<![CDATA[<p>Rain &amp; <b>wind</b></p><p>today</p>]]>", "Rain & wind today"),
        ("&lt;p&gt;Rain &amp;amp; wind&lt;/p&gt;", "Rain & wind"),
        ("<![CDATA[Rain<script>track()</script><style>p {}</style>]]>", "Rain"),
        ("<![CDATA[Below 5 < 6 & rising]]>", "Below 5 < 6 & rising"),
        ("Rain\n   and   wind", "Rain and wind"),
    ],
)
async def test_feed_html_becomes_plain_text(written: str, expected: str) -> None:
    titled = await extract_listed(rss(item(f"<title>{written}</title>")))
    described = await extract_listed(
        rss(item(f"<title>Any title</title><description>{written}</description>"))
    )

    assert titled.title == Extracted(expected, FEED)
    assert described.excerpt == Extracted(expected, FEED)


async def test_full_feed_content_is_not_returned() -> None:
    full_text = "Every word of the article. " * 100

    links = await list_feed(
        rss(
            item(
                f"<content:encoded>{full_text}</content:encoded>",
                "<description>The river rose.</description>",
            ),
            item(f"<description>{full_text}</description>", link="/a/2"),
            item(f"<content:encoded>{full_text}</content:encoded>", link="/a/3"),
        )
    )

    shortened = Extracted((full_text[:300].rstrip(),), FEED)
    assert [link.metadata for link in links] == [
        {BuiltInField.EXCERPT: Extracted(("The river rose.",), FEED)},
        {BuiltInField.EXCERPT: shortened},
        {BuiltInField.EXCERPT: shortened},
    ]


async def test_only_pictures_are_used_as_the_image() -> None:
    links = await list_feed(
        rss(
            item(
                '<enclosure url="/talk.mp3" type="audio/mpeg" length="1"/>',
                '<media:content url="/clip.mp4" type="video/mp4"/>',
                '<media:thumbnail url="/small.jpg"/>',
            )
        )
    )

    assert links[0].metadata == {
        BuiltInField.IMAGE_URL: Extracted(("https://www.news.example/small.jpg",), FEED)
    }


@pytest.mark.parametrize(
    "written",
    [
        "editor@news.example (Somchai)",
        "Somchai (editor@news.example)",
        "Somchai &lt;editor@news.example&gt;",
    ],
)
async def test_an_email_address_is_left_out_of_the_author(written: str) -> None:
    links = await list_feed(rss(item(f"<author>{written}</author>")))

    assert links[0].metadata == {BuiltInField.AUTHOR: Extracted(("Somchai",), FEED)}


async def test_an_author_keeps_words_in_brackets() -> None:
    links = await list_feed(rss(item("<author>Somchai (Bangkok)</author>")))

    assert links[0].metadata == {BuiltInField.AUTHOR: Extracted(("Somchai (Bangkok)",), FEED)}


async def test_an_author_given_only_as_an_email_address_is_left_out() -> None:
    links = await list_feed(rss(item("<author>editor@news.example</author>")))

    assert links == [ArticleLink(ARTICLE_URL)]


@pytest.mark.parametrize(
    ("codec", "declared", "content_type"),
    [
        ("utf-8", "utf-8", "application/xml"),
        ("utf-8", "utf-8", "text/xml"),
        ("cp874", "TIS-620", "application/xml"),
        ("cp874", "windows-874", "text/xml"),
        ("cp874", "utf-8", "application/rss+xml; charset=tis-620"),
    ],
)
async def test_reads_a_thai_feed_with_no_zone_in_its_dates(
    codec: str, declared: str, content_type: str
) -> None:
    feed = rss(item("<title>น้ำท่วม “ภาคใต้”</title><pubDate>26 ธ.ค. 2569 14:30</pubDate>"))
    feed = feed.replace('version="1.0"', f'version="1.0" encoding="{declared}"')

    article = await extract_listed(feed.encode(codec), content_type=content_type)

    assert article.title == Extracted("น้ำท่วม “ภาคใต้”", FEED)
    assert article.published_at == Extracted(
        ArticleTime(datetime(2026, 12, 26, 7, 30, tzinfo=UTC), is_date_only=False), FEED
    )


async def test_feed_dates_without_a_zone_use_the_source_zone() -> None:
    article = await extract_listed(
        rss(item("<title>Flood</title><pubDate>2026-12-26 14:30</pubDate>")),
        rules=SourceRules(timezone="Asia/Tokyo"),
    )

    assert article.published_at == Extracted(
        ArticleTime(datetime(2026, 12, 26, 5, 30, tzinfo=UTC), is_date_only=False), FEED
    )


async def test_reads_a_feed_with_broken_xml() -> None:
    broken = rss(item("<title>Rain & wind</title>"), item(link="/a/2")).removesuffix(
        "</channel></rss>"
    )

    assert await list_feed(broken) == [
        ArticleLink(ARTICLE_URL, {BuiltInField.TITLE: Extracted(("Rain & wind",), FEED)}),
        ArticleLink("https://www.news.example/a/2"),
    ]


async def test_an_entry_with_misplaced_closing_tags_is_still_listed() -> None:
    assert await listed_urls(rss(item("<title>Flood</link></content:encoded>"))) == [ARTICLE_URL]


async def test_unknown_elements_do_not_replace_the_metadata_of_the_feed() -> None:
    unknown = "<authors>Unknown</authors><links>Unknown</links><tags>Unknown</tags>"

    links = await list_feed(rss(item("<title>Flood</title>", unknown)))

    assert links[0].url == ARTICLE_URL
    assert links[0].metadata[BuiltInField.TITLE] == Extracted(("Flood",), FEED)


async def test_a_very_long_word_does_not_hold_up_the_crawler() -> None:
    feed = rss(item(f"<author>{'a' * 60_000}</author>"))
    started_at = time.process_time()

    links = await list_feed(feed)

    assert [link.url for link in links] == [ARTICLE_URL]
    assert time.process_time() - started_at < 5


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Not a feed",
        "<html><body><p>A web page</p></body></html>",
        "<unclosed",
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url>',
        rss(item("<title>&#x110000;</title>")),
        rss(item("<title>&#xD800;</title>")).replace("</rss>", ""),
    ],
)
async def test_something_that_is_not_a_readable_feed_fails(body: str) -> None:
    with pytest.raises(CrawlError) as failure:
        await list_feed(body)

    assert failure.value.kind == FailureKind.NOT_PARSEABLE


async def test_a_body_that_is_a_file_path_is_not_opened(tmp_path: Path) -> None:
    local_feed = tmp_path / "feed.xml"
    local_feed.write_text(rss(item("<title>Local</title>")))

    with pytest.raises(CrawlError) as failure:
        await list_feed(str(local_feed))

    assert failure.value.kind == FailureKind.NOT_PARSEABLE


async def test_a_body_that_is_an_address_is_not_fetched(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[object] = []
    monkeypatch.setattr("urllib.request.OpenerDirector.open", lambda *args: opened.append(args))
    internet = internet_with_feed("https://www.news.example/other-feed")

    with pytest.raises(CrawlError) as failure:
        await internet.crawler().list_articles(Candidate(FEED_URL), SourceRules())

    assert failure.value.kind == FailureKind.NOT_PARSEABLE
    assert opened == []
    assert internet.requested("https://www.news.example/other-feed") == []


async def test_external_entities_are_not_loaded(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET")
    doctype = f'<!DOCTYPE rss [<!ENTITY local SYSTEM "{secret.as_uri()}">]>'
    feed = rss(item("<title>Flood &local;</title>")).replace("<rss", f"{doctype}<rss", 1)

    links = await list_feed(feed)

    assert [link.url for link in links] == [ARTICLE_URL]
    assert "SECRET" not in str(links)


def child(name: str, last_modified: str = "") -> str:
    lastmod = f"<lastmod>{last_modified}</lastmod>" if last_modified else ""
    return f"<sitemap><loc>{child_url(name)}</loc>{lastmod}</sitemap>"


def child_url(name: str) -> str:
    return f"https://www.news.example/{name}.xml"


def article_url(name: str) -> str:
    return f"https://www.news.example/{name}"


def internet_with_index(*children: str, working: Iterable[str]) -> FakeInternet:
    """Each working child lists one article that carries the child's name."""
    internet = internet_with_feed(sitemap_index(*children))
    for name in working:
        sitemap = news_sitemap(news(name, link=article_url(name)))
        internet.add_page(child_url(name), Reply(body=sitemap.encode()))
    return internet


async def listed_from(internet: FakeInternet) -> list[str]:
    links = await internet.crawler().list_articles(Candidate(FEED_URL), SourceRules())
    return [link.url for link in links]


async def test_lists_news_sitemap_articles_with_the_metadata_of_the_sitemap() -> None:
    links = await list_feed(
        news_sitemap(
            f"<url><loc>\n  {ARTICLE_URL}\n</loc><lastmod>2026-12-27</lastmod>",
            "<news:news><news:publication><news:name>Example News</news:name></news:publication>",
            "<news:publication_date>2026-12-26T14:30:00+07:00</news:publication_date>",
            "<news:title><![CDATA[Rain &amp; wind]]></news:title>",
            "<news:keywords>river, rain</news:keywords></news:news>",
            "<image:image><image:loc>/flood.jpg</image:loc></image:image></url>",
        )
    )

    assert links == [
        ArticleLink(
            ARTICLE_URL,
            {
                BuiltInField.TITLE: Extracted(("Rain & wind",), SITEMAP),
                BuiltInField.PUBLISHED_AT: Extracted(("2026-12-26T14:30:00+07:00",), SITEMAP),
                BuiltInField.UPDATED_AT: Extracted(("2026-12-27",), SITEMAP),
                BuiltInField.TAGS: Extracted(("river, rain",), SITEMAP),
                BuiltInField.IMAGE_URL: Extracted(("https://www.news.example/flood.jpg",), SITEMAP),
            },
        )
    ]


async def test_sitemap_entries_without_news_data_are_ignored() -> None:
    sitemap = news_sitemap("<url><loc>https://www.news.example/about</loc></url>", news("Flood"))

    assert await listed_urls(sitemap) == [ARTICLE_URL]


async def test_a_sitemap_without_news_lists_nothing() -> None:
    assert await listed_urls(news_sitemap(f"<url><loc>{ARTICLE_URL}</loc></url>")) == []


async def test_a_sitemap_entry_without_a_usable_link_is_skipped() -> None:
    sitemap = news_sitemap(
        "<url><news:news/></url>", news("Flood", link="mailto:a@news.example"), news("Flood")
    )

    assert await listed_urls(sitemap) == [ARTICLE_URL]


async def test_a_link_repeated_in_a_sitemap_is_listed_once_with_its_first_metadata() -> None:
    links = await list_feed(news_sitemap(news("First"), news("Second")))

    assert links == [
        ArticleLink(ARTICLE_URL, {BuiltInField.TITLE: Extracted(("First",), SITEMAP)}),
    ]


async def test_reads_a_thai_sitemap_that_starts_with_a_blank_line() -> None:
    sitemap = news_sitemap(news("น้ำท่วม")).replace("?>", ' encoding="TIS-620"?>', 1)

    article = await extract_listed(f"\n{sitemap}".encode("cp874"))

    assert article.title == Extracted("น้ำท่วม", SITEMAP)


async def test_a_sitemap_index_is_read_newest_first_up_to_five_sitemaps() -> None:
    internet = internet_with_index(
        child("a"),
        child("b", "2026-12-20"),
        child("c", "2026-12-26T01:00:00+07:00"),
        child("d", "2026-12-25T20:00:00Z"),
        child("e", "2026-12-24"),
        child("f", "2026-12-23"),
        child("g", "2026-12-22"),
        working="abcdefg",
    )

    assert await listed_from(internet) == [article_url(name) for name in "dcefg"]
    assert internet.requested(child_url("a")) == internet.requested(child_url("b")) == []


async def test_sitemaps_without_a_date_are_read_last_in_the_order_given() -> None:
    internet = internet_with_index(
        child("a"), child("b", "soon"), child("c", "2026-12-20"), working="abc"
    )

    assert await listed_from(internet) == [article_url(name) for name in "cab"]


async def test_undated_sitemaps_with_news_in_their_address_are_read_before_other_undated_ones() -> (
    None
):
    internet = internet_with_index(
        *(child(name) for name in "abcde"),
        child("news-f"),
        child("g", "2026-12-20"),
        working=["a", "b", "c", "d", "e", "news-f", "g"],
    )

    assert await listed_from(internet) == [
        article_url(name) for name in ["g", "news-f", "a", "b", "c"]
    ]


async def test_a_sitemap_repeated_in_an_index_is_read_once() -> None:
    internet = internet_with_index(child("a"), child("a"), working="a")

    assert await listed_from(internet) == [article_url("a")]
    assert len(internet.requested(child_url("a"))) == 1


@pytest.mark.parametrize(
    "failing",
    [
        Reply(404),
        Reply(body=b"Not a sitemap"),
        Reply(body=gzip.compress(b"x" * (FIVE_MEGABYTES + 1))),
    ],
    ids=["missing", "unreadable", "too large"],
)
async def test_a_failing_sitemap_does_not_lose_the_others(failing: Reply) -> None:
    internet = internet_with_index(child("a"), child("b"), child("c"), working="ac")
    internet.add_page(child_url("b"), failing)

    assert await listed_from(internet) == [article_url("a"), article_url("c")]


async def test_an_index_reports_a_failure_when_no_article_was_found() -> None:
    internet = internet_with_index(child("a"), child("b"), working="")
    internet.add_page(child_url("b"), Reply(body=news_sitemap().encode()))

    with pytest.raises(CrawlError) as failure:
        await listed_from(internet)

    assert failure.value.status == 404


async def test_an_index_is_left_alone_after_the_site_asks_for_a_long_wait() -> None:
    internet = internet_with_index(child("a"), child("b"), child("c"), working="ac")
    internet.add_page(child_url("b"), Reply(429, headers={"Retry-After": "3600"}))

    assert await listed_from(internet) == [article_url("a")]
    assert internet.requested(child_url("c")) == []


async def test_a_long_wait_on_another_host_does_not_lose_the_other_sitemaps() -> None:
    internet = internet_with_index(child("a"), child("b"), child("c"), working="c")
    internet.add_site("maps.example", addresses=("93.184.216.35",))
    internet.add_page(child_url("a"), redirect("https://maps.example/a.xml"))
    internet.add_page("https://maps.example/a.xml", Reply(429, headers={"Retry-After": "3600"}))
    internet.add_page(child_url("b"), redirect("https://maps.example/b.xml"))

    assert await listed_from(internet) == [article_url("c")]
    assert internet.requested("https://maps.example/b.xml") == []


async def test_an_index_inside_an_index_is_not_followed() -> None:
    internet = internet_with_index(child("a"), child("b"), working="bc")
    internet.add_page(child_url("a"), Reply(body=sitemap_index(child("c")).encode()))

    assert await listed_from(internet) == [article_url("b")]
    assert internet.requested(child_url("c")) == []


async def test_external_entities_in_a_sitemap_are_not_loaded(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET")
    doctype = f'<!DOCTYPE urlset [<!ENTITY local SYSTEM "{secret.as_uri()}">]>'
    sitemap = news_sitemap(news("Flood &local;")).replace("<urlset", f"{doctype}<urlset", 1)

    assert await list_feed(sitemap) == [
        ArticleLink(ARTICLE_URL, {BuiltInField.TITLE: Extracted(("Flood",), SITEMAP)})
    ]


async def test_reads_a_gzipped_sitemap() -> None:
    compressed = gzip.compress(news_sitemap(news("Flood")).encode())

    links = await list_feed(compressed, content_type="application/x-gzip")

    assert [link.url for link in links] == [ARTICLE_URL]


async def test_a_gzipped_sitemap_that_expands_past_five_megabytes_is_refused() -> None:
    sitemap = news_sitemap(news("Flood"), " " * FIVE_MEGABYTES)

    with pytest.raises(CrawlError) as failure:
        await list_feed(gzip.compress(sitemap.encode()), content_type="application/x-gzip")

    assert failure.value.kind == FailureKind.TOO_LARGE


async def test_a_gzipped_sitemap_that_is_cut_short_is_not_readable() -> None:
    compressed = gzip.compress(news_sitemap(news("Flood")).encode())

    with pytest.raises(CrawlError) as failure:
        await list_feed(compressed[:-10], content_type="application/x-gzip")

    assert failure.value.kind == FailureKind.NOT_PARSEABLE


LISTING_URL = "https://www.news.example/latest"


async def listed_from_page(
    *parts: str, rule: FieldRule, content_type: str = "text/html; charset=utf-8"
) -> list[ArticleLink]:
    internet = FakeInternet()
    internet.add_site("www.news.example")
    reply = Reply(body="".join(parts).encode(), headers={"Content-Type": content_type})
    internet.add_page(LISTING_URL, reply)
    return await internet.crawler().list_articles(
        Candidate(LISTING_URL, is_listing_page=True), SourceRules(article_links=rule)
    )


async def test_lists_the_links_a_rule_matches_in_page_order() -> None:
    links = await listed_from_page(
        '<a href="/about">About</a>',
        '<a class="story" href="https://www.news.example/a/2">Drought</a>',
        '<a class="story" href="/a/1">Flood</a>',
        rule=FieldRule("a.story"),
    )

    assert links == [ArticleLink("https://www.news.example/a/2"), ArticleLink(ARTICLE_URL)]


async def test_lists_the_link_inside_each_element_a_rule_matches() -> None:
    links = await listed_from_page(
        '<div class="card"><h2><a href="/a/1">Flood</a></h2></div>',
        '<div class="card"><a href="/a/2">Drought</a></div>',
        rule=FieldRule(".card"),
    )

    assert links == [ArticleLink(ARTICLE_URL), ArticleLink("https://www.news.example/a/2")]


async def test_an_element_may_link_to_its_article_more_than_once() -> None:
    links = await listed_from_page(
        '<div class="card"><a href="/a/1"><img src="/flood.jpg"></a><a href="/a/1">Flood</a>',
        '<a href="javascript:share()">Share</a></div>',
        rule=FieldRule(".card"),
    )

    assert links == [ArticleLink(ARTICLE_URL)]


async def test_links_to_parts_of_the_same_page_count_as_one_link() -> None:
    links = await listed_from_page(
        '<div class="card"><a href="/a/1">Flood</a><a href="/a/1#comments">3 comments</a></div>',
        rule=FieldRule(".card"),
    )

    assert links == [ArticleLink(ARTICLE_URL)]


async def test_an_article_also_linked_by_its_comments_is_listed_once() -> None:
    links = await listed_from_page(
        '<a href="/a/1#comments">3 comments</a><a href="/a/1">Flood</a>', rule=FieldRule("a")
    )

    assert links == [ArticleLink(ARTICLE_URL)]


async def test_an_element_with_links_to_different_pages_is_skipped() -> None:
    links = await listed_from_page(
        '<div class="card"><a href="/weather">Weather</a><a href="/a/2">Drought</a></div>',
        '<div class="card"><a href="/a/1">Flood</a></div>',
        rule=FieldRule(".card"),
    )

    assert links == [ArticleLink(ARTICLE_URL)]


async def test_a_link_repeated_on_a_page_is_listed_once() -> None:
    links = await listed_from_page(
        '<a href="/a/1">Flood</a><a href="/a/2">Drought</a>',
        f'<a href="{ARTICLE_URL}">Flood</a>',
        rule=FieldRule("a"),
    )

    assert links == [ArticleLink(ARTICLE_URL), ArticleLink("https://www.news.example/a/2")]


async def test_links_that_are_not_web_addresses_are_skipped() -> None:
    links = await listed_from_page(
        '<a href="javascript:void(0)">Menu</a><a href="mailto:editor@news.example">Email</a>',
        '<a href="">Empty</a><a>None</a><a href="/a/1">Flood</a>',
        rule=FieldRule("a"),
    )

    assert links == [ArticleLink(ARTICLE_URL)]


async def test_relative_links_follow_the_base_address_given_in_the_page() -> None:
    links = await listed_from_page(
        '<base href="/a/"><a href="1">Flood</a>',
        rule=FieldRule("a"),
    )

    assert links == [ArticleLink(ARTICLE_URL)]


async def test_a_rule_can_read_the_link_from_another_attribute() -> None:
    links = await listed_from_page(
        '<div class="card" data-url="/a/1"><a href="/weather">Weather</a></div>',
        rule=FieldRule(".card", attribute="data-url"),
    )

    assert links == [ArticleLink(ARTICLE_URL)]


@pytest.mark.parametrize("selector", [".missing", "p"])
async def test_a_rule_that_finds_no_links_fails(selector: str) -> None:
    with pytest.raises(CrawlError, match="found no links") as failure:
        await listed_from_page('<p>News</p><a href="/a/1">Flood</a>', rule=FieldRule(selector))

    assert failure.value.kind == FailureKind.NOT_PARSEABLE


async def test_a_listing_page_that_is_not_a_web_page_fails() -> None:
    with pytest.raises(CrawlError, match="Expected a web page") as failure:
        await listed_from_page(
            '<a href="/a/1">Flood</a>', rule=FieldRule("a"), content_type="application/pdf"
        )

    assert failure.value.kind == FailureKind.NOT_PARSEABLE


async def test_a_listing_page_without_a_rule_is_refused_before_any_request() -> None:
    internet = FakeInternet()
    internet.add_site("www.news.example")

    with pytest.raises(InvalidRuleError, match="article_links"):
        await internet.crawler().list_articles(
            Candidate(LISTING_URL, is_listing_page=True), SourceRules()
        )

    assert internet.connections == []


async def test_a_deeply_nested_listing_page_does_not_hold_up_the_crawler() -> None:
    started_at = time.perf_counter()

    with pytest.raises(CrawlError):
        await listed_from_page("<div>" * 100_000, rule=FieldRule("div"))

    assert time.perf_counter() - started_at < 5
