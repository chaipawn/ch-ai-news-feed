import json

import pytest

from crawler.article_pages import LINK, extract, extract_bytes, json_ld, meta, news_article
from news_feed.crawler import CrawlError, Extracted, FailureKind, FieldSource

JSON_LD = FieldSource.JSON_LD
META = FieldSource.META
PAGE = FieldSource.PAGE


async def test_returns_the_link_that_was_followed() -> None:
    assert (await extract()).url == LINK


async def test_title_uses_json_ld_then_meta_then_heading_then_page_title() -> None:
    page_title = "<title>From title</title>"
    heading = "<h1>From <b>heading</b></h1>"
    tag = meta("og:title", "From meta")
    structured = news_article(headline="From JSON-LD")

    assert (await extract(structured, tag, heading, title=page_title)).title == Extracted(
        "From JSON-LD", JSON_LD
    )
    assert (await extract(tag, heading, title=page_title)).title == Extracted("From meta", META)
    assert (await extract(heading, title=page_title)).title == Extracted("From heading", PAGE)
    assert (await extract(title=page_title)).title == Extracted("From title", PAGE)


async def test_excerpt_uses_json_ld_then_meta_then_first_paragraph() -> None:
    paragraph = "<p>The river rose by two metres overnight, officials said.</p>"
    tag = meta("og:description", "From meta")
    structured = news_article(description="From JSON-LD")

    assert (await extract(structured, tag, paragraph)).excerpt == Extracted("From JSON-LD", JSON_LD)
    assert (await extract(tag, paragraph)).excerpt == Extracted("From meta", META)
    assert (await extract(paragraph)).excerpt == Extracted(
        "The river rose by two metres overnight, officials said.", PAGE
    )


async def test_author_uses_json_ld_then_meta() -> None:
    tag = '<meta name="author" content="From meta">'

    article = await extract(news_article(author={"@type": "Person", "name": "Somchai"}), tag)

    assert article.author == Extracted("Somchai", JSON_LD)
    assert (await extract(tag)).author == Extracted("From meta", META)


async def test_section_uses_json_ld_then_meta() -> None:
    tag = meta("article:section", "From meta")

    article = await extract(news_article(articleSection=["Politics", "Latest"]), tag)

    assert article.section == Extracted("Politics", JSON_LD)
    assert (await extract(tag)).section == Extracted("From meta", META)


async def test_tags_use_json_ld_then_meta() -> None:
    tags = meta("article:tag", "flood") + meta("article:tag", "weather")

    article = await extract(news_article(keywords="river, rain,river"), tags)

    assert article.tags == Extracted(("river", "rain"), JSON_LD)
    assert (await extract(tags)).tags == Extracted(("flood", "weather"), META)


async def test_image_uses_json_ld_then_meta_and_becomes_an_absolute_link() -> None:
    tag = meta("og:image", "/meta.jpg")
    image = [{"@type": "ImageObject", "url": "/json.jpg"}]

    assert (await extract(news_article(image=image), tag)).image_url == Extracted(
        "https://www.news.example/json.jpg", JSON_LD
    )
    assert (await extract(tag)).image_url == Extracted("https://www.news.example/meta.jpg", META)


async def test_optional_fields_without_a_source_are_empty() -> None:
    article = await extract()

    assert article.excerpt is None
    assert article.author is None
    assert article.section is None
    assert article.tags is None
    assert article.image_url is None
    assert article.canonical_url is None


async def test_unusable_values_fall_back_to_the_next_source() -> None:
    article = await extract(
        news_article(
            headline="  ",
            description=None,
            author={"@id": "#writer"},
            articleSection=7,
            keywords=[],
            image="data:image/png;base64,AAAA",
        ),
        meta("og:title", "Title"),
        meta("og:description", "Excerpt"),
        meta("article:author", "https://social.example/writer"),
        '<meta name="author" content="Writer">',
        meta("article:section", "Section"),
        '<meta name="keywords" content="tag">',
        meta("og:image", "https://images.example/a.jpg"),
    )

    assert article.title == Extracted("Title", META)
    assert article.excerpt == Extracted("Excerpt", META)
    assert article.author == Extracted("Writer", META)
    assert article.section == Extracted("Section", META)
    assert article.tags == Extracted(("tag",), META)
    assert article.image_url == Extracted("https://images.example/a.jpg", META)


async def test_several_authors_are_joined() -> None:
    article = await extract(news_article(author=[{"name": "Somchai"}, "Malee"]))

    assert article.author == Extracted("Somchai, Malee", JSON_LD)


async def test_a_page_without_a_title_fails() -> None:
    with pytest.raises(CrawlError) as failure:
        await extract("<h1> </h1><p>Some text</p>", title="")

    assert failure.value.kind == FailureKind.MISSING_TITLE


@pytest.mark.parametrize(
    "data",
    [
        [{"@type": "Organization", "name": "Site"}, {"@type": "Article", "headline": "Found"}],
        {
            "@graph": [
                {"@type": "WebPage", "name": "Wrong"},
                {"@type": ["Article", "BlogPosting"], "headline": "Found"},
            ]
        },
        [{"@graph": [{"@type": "https://schema.org/NewsArticle", "headline": "Found"}]}],
    ],
    ids=["list", "graph", "graph in a list"],
)
async def test_finds_the_article_inside_json_ld(data: object) -> None:
    assert (await extract(json_ld(data))).title == Extracted("Found", JSON_LD)


@pytest.mark.parametrize(
    "broken",
    ['{"@type": "NewsArticle", "headline": ', "", "[" * 200_000, "null", '"text"'],
    ids=["cut off", "empty", "too deep", "null", "string"],
)
async def test_skips_broken_json_ld(broken: str) -> None:
    broken_block = f'<script type="application/ld+json">{broken}</script>'

    article = await extract(broken_block, news_article(headline="Readable"))

    assert article.title == Extracted("Readable", JSON_LD)


async def test_reads_json_ld_with_line_breaks_inside_text() -> None:
    block = '{"@type": "NewsArticle", "headline": "Two\nlines"}'

    article = await extract(f'<script type="application/ld+json">{block}</script>')

    assert article.title == Extracted("Two lines", JSON_LD)


async def test_ignores_json_ld_that_does_not_describe_an_article() -> None:
    article = await extract(json_ld({"@type": "WebSite", "headline": "Site"}))

    assert article.title == Extracted("Any title", PAGE)


async def test_does_not_mix_in_values_from_another_article() -> None:
    article = await extract(
        news_article(headline="Main"), news_article(headline="Related", author="Someone else")
    )

    assert article.title == Extracted("Main", JSON_LD)
    assert article.author is None


async def test_text_that_cannot_be_stored_as_utf_8_is_replaced() -> None:
    block = r'{"@type": "NewsArticle", "headline": "Bad \ud800", "image": "/\ud800.jpg"}'

    article = await extract(f'<script type="application/ld+json">{block}</script>')

    assert article.title == Extracted("Bad ?", JSON_LD)


THAI_TITLE = "น้ำท่วมกรุงเทพฯ"


@pytest.mark.parametrize(
    ("charset", "codec"),
    [("utf-8", "utf-8"), ("TIS-620", "tis-620"), ("windows-874", "cp874")],
)
@pytest.mark.parametrize("declared_in", ["header", "page"])
async def test_reads_thai_encodings(charset: str, codec: str, declared_in: str) -> None:
    in_header = declared_in == "header"
    declaration = "" if in_header else f'<meta charset="{charset}">'
    content_type = f"text/html; charset={charset}" if in_header else "text/html"

    article = await extract_bytes(
        f"{declaration}<title>{THAI_TITLE}</title>".encode(codec), content_type
    )

    assert article.title.value == THAI_TITLE


async def test_reads_windows_874_quotes_on_a_page_declared_as_tis_620() -> None:
    body = "<title>“ข่าว”</title>".encode("cp874")

    article = await extract_bytes(body, "text/html; charset=tis-620")

    assert article.title.value == "“ข่าว”"


@pytest.mark.parametrize("wrong", ["utf-8", "no-such-charset"])
async def test_uses_the_encoding_in_the_page_when_the_header_is_wrong(wrong: str) -> None:
    body = f'<meta charset="tis-620"><title>{THAI_TITLE}</title>'.encode("tis-620")

    article = await extract_bytes(body, f"text/html; charset={wrong}")

    assert article.title.value == THAI_TITLE


async def test_a_damaged_character_does_not_spoil_the_rest_of_the_page() -> None:
    body = b"<title>" + THAI_TITLE.encode() + b" \xff</title>"

    article = await extract_bytes(body, "text/html; charset=utf-8")

    assert article.title.value == f"{THAI_TITLE} \N{REPLACEMENT CHARACTER}"


async def test_excerpt_is_plain_text() -> None:
    article = await extract(
        news_article(description="<p>Rain &amp; <b>wind</b>s</p><p>More\n\n rain</p>")
    )

    assert article.excerpt == Extracted("Rain & winds More rain", JSON_LD)


async def test_excerpt_from_the_page_skips_menus_and_short_lines() -> None:
    article = await extract(
        "<nav><p>Home, politics, business, sport, and everything else we cover</p></nav>",
        "<p>26 December 2026</p>",
        "<p>The river rose by two metres<br>overnight, <b>officials</b> said.</p>",
        "<p>A second paragraph that should never be part of the excerpt.</p>",
    )

    assert article.excerpt == Extracted(
        "The river rose by two metres overnight, officials said.", PAGE
    )


async def test_an_excerpt_that_only_repeats_the_title_falls_back_to_the_next_source() -> None:
    title = "River rises by two metres"
    structured = news_article(headline=title, description=title)
    tag = meta("og:description", f" {title} ")

    article = await extract(
        structured, tag, "<p>The river rose by two metres overnight, officials said.</p>"
    )

    assert article.excerpt == Extracted(
        "The river rose by two metres overnight, officials said.", PAGE
    )
    assert (await extract(structured, tag)).excerpt is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ก" * 300, "ก" * 300),
        ("ก" * 301, "ก" * 300),
        ("ก" * 299 + "กา" + "ก" * 9, "ก" * 299),
        ("ก" * 298 + "ก้ำ" + "ก" * 9, "ก" * 298),
        ("ก" * 299 + "เก" + "ก" * 9, "ก" * 299),
        ("ก" * 298 + "แก้" + "ก" * 9, "ก" * 298),
        ("ก" * 299 + " " + "ก" * 9, "ก" * 299),
    ],
    ids=[
        "exactly at the limit",
        "between consonants",
        "before a following vowel",
        "before a tone mark and vowel",
        "after a leading vowel",
        "between a leading vowel and a tone mark",
        "at a space",
    ],
)
async def test_a_long_excerpt_is_cut_between_thai_syllables(text: str, expected: str) -> None:
    article = await extract(news_article(description=text))

    assert article.excerpt == Extracted(expected, JSON_LD)


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("https://www.news.example/story", "https://www.news.example/story"),
        ("https://news.example/story", "https://news.example/story"),
        ("/story", "https://www.news.example/story"),
    ],
    ids=["same host", "without www", "relative"],
)
async def test_returns_a_canonical_link_on_the_same_site(href: str, expected: str) -> None:
    article = await extract(f'<link rel="canonical" href="{href}">')

    assert article.canonical_url == Extracted(expected, PAGE)


@pytest.mark.parametrize(
    "href",
    [
        "https://other.example/story",
        "https://news.example.other.example/story",
        "javascript:alert(1)",
        "http://[broken",
        "http://xn--a/",
        "",
    ],
)
async def test_ignores_a_canonical_link_that_is_not_on_the_same_site(href: str) -> None:
    article = await extract(f'<link rel="canonical" href="{href}">')

    assert article.canonical_url is None


@pytest.mark.parametrize("nested", ["<h1>", "<h1><div>", "<p><span>"])
async def test_reads_a_page_with_very_deep_nesting(nested: str) -> None:
    article = await extract(nested * 20_000)

    assert article.title == Extracted("Any title", PAGE)
    assert article.excerpt is None


async def test_raw_metadata_holds_the_json_ld_and_meta_tags_as_json() -> None:
    website = {"@type": "WebSite", "name": "เว็บข่าว"}
    story = {"@type": "NewsArticle", "headline": "Flood", "wordCount": 120, "isPartOf": None}

    article = await extract(
        json_ld(website),
        json_ld(story),
        meta("og:title", "น้ำท่วม"),
        meta("article:tag", "flood"),
        meta("article:tag", "weather"),
    )

    assert json.loads(article.raw_metadata) == {
        "json_ld": [website, story],
        "meta": {"og:title": ["น้ำท่วม"], "article:tag": ["flood", "weather"]},
    }


async def test_raw_metadata_of_a_page_without_any_is_empty() -> None:
    assert json.loads((await extract()).raw_metadata) == {"json_ld": [], "meta": {}}


@pytest.mark.parametrize(
    "name", ["articleBody", "text", "schema:articleBody", "https://schema.org/text", "ArticleBody"]
)
async def test_raw_metadata_leaves_out_article_text_at_every_depth(name: str) -> None:
    article = await extract(
        json_ld({"@graph": [{"headline": "Flood", name: "Short", "hasPart": [{name: ["Short"]}]}]})
    )

    assert json.loads(article.raw_metadata)["json_ld"] == [
        {"@graph": [{"headline": "Flood", "hasPart": [{}]}]}
    ]


async def test_raw_metadata_leaves_out_long_strings_under_any_name() -> None:
    longest_kept = "ก" * 1000
    too_long = "ก" * 1001

    article = await extract(
        json_ld({"a": longest_kept, "b": too_long, "c": {"d": [too_long, "e"]}, too_long: "f"}),
        json_ld(too_long),
        meta("description", too_long),
        meta("og:description", longest_kept),
    )

    assert json.loads(article.raw_metadata) == {
        "json_ld": [{"a": longest_kept, "c": {"d": ["e"]}}],
        "meta": {"description": [], "og:description": [longest_kept]},
    }


async def test_oversized_raw_metadata_drops_only_the_largest_entries() -> None:
    thai_text = "ก" * 900
    story = {"@type": "NewsArticle", "headline": "Flood"}

    article = await extract(
        json_ld({"@type": "ItemList", "itemListElement": [thai_text] * 20}),
        json_ld(story),
        *[meta("article:tag", thai_text)] * 10,
        meta("og:title", "Flood"),
    )

    assert len(article.raw_metadata.encode()) <= 64 * 1024
    assert json.loads(article.raw_metadata) == {
        "json_ld": [story],
        "meta": {"article:tag": [thai_text] * 10, "og:title": ["Flood"]},
    }


async def test_raw_metadata_fills_the_limit_when_there_are_many_small_entries() -> None:
    article = await extract(*(meta(f"tag-{number}", "น้ำ") for number in range(10_000)))

    assert 64 * 1024 - 100 < len(article.raw_metadata.encode()) <= 64 * 1024


@pytest.mark.parametrize(
    ("value", "expected"),
    [("NaN", None), ("-Infinity", None), ("1e999", None), (r'"Bad \ud800"', "Bad ?")],
)
async def test_raw_metadata_is_valid_when_the_page_has_values_json_cannot_hold(
    value: str, expected: object
) -> None:
    block = f'<script type="application/ld+json">{{"value": {value}}}</script>'

    article = await extract(block)

    article.raw_metadata.encode()
    assert json.loads(article.raw_metadata)["json_ld"] == [{"value": expected}]


async def test_raw_metadata_skips_json_ld_that_is_nested_too_deeply() -> None:
    deep = "[" * 5_000 + "]" * 5_000

    article = await extract(
        f'<script type="application/ld+json">{deep}</script>', json_ld({"name": "Flood"})
    )

    assert json.loads(article.raw_metadata)["json_ld"] == [{"name": "Flood"}]
