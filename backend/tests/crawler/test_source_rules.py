from datetime import UTC, datetime

import pytest

from crawler.article_pages import LINK, extract, meta, news_article
from crawler.fake_internet import FakeInternet, Reply
from news_feed.crawler import (
    ArticleLink,
    ArticleTime,
    BuiltInField,
    CrawlError,
    Extracted,
    ExtractedArticle,
    FailureKind,
    FieldRule,
    FieldSource,
    RuleWarning,
    SourceRules,
)

RULE = FieldSource.RULE
JSON_LD = FieldSource.JSON_LD


def overriding(field: BuiltInField, rule: FieldRule) -> SourceRules:
    return SourceRules(overrides={field: rule})


async def extract_custom(rule: FieldRule, *parts: str) -> ExtractedArticle:
    return await extract(*parts, rules=SourceRules(custom={"topic": rule}))


@pytest.mark.parametrize(
    ("field", "shown", "expected"),
    [
        (BuiltInField.TITLE, "Flood", "Flood"),
        (BuiltInField.EXCERPT, "Short lead", "Short lead"),
        (
            BuiltInField.PUBLISHED_AT,
            "26 ธ.ค. 2569 14:30 น.",
            ArticleTime(datetime(2026, 12, 26, 7, 30, tzinfo=UTC), is_date_only=False),
        ),
        (
            BuiltInField.UPDATED_AT,
            "26 ธ.ค. 2569",
            ArticleTime(datetime(2026, 12, 25, 17, tzinfo=UTC), is_date_only=True),
        ),
        (BuiltInField.AUTHOR, "Malee", "Malee"),
        (BuiltInField.SECTION, "Weather", "Weather"),
        (BuiltInField.TAGS, "river, rain", ("river", "rain")),
        (BuiltInField.IMAGE_URL, "/rule.jpg", "https://www.news.example/rule.jpg"),
    ],
)
async def test_a_rule_wins_over_every_other_source(
    field: BuiltInField, shown: str, expected: object
) -> None:
    article = await extract(
        news_article(
            headline="Other",
            description="Other",
            datePublished="2020-01-01",
            dateModified="2020-01-01",
            author="Other",
            articleSection="Other",
            keywords="other",
            image="/other.jpg",
        ),
        f'<div class="wanted">{shown}</div>',
        rules=overriding(field, FieldRule(".wanted")),
    )

    assert getattr(article, field) == Extracted(expected, RULE)
    assert article.warnings == ()


async def test_captures_tags_shown_only_as_links() -> None:
    article = await extract(
        '<a href="/tag/flood">Flood</a><a href="/about">About</a><a href="/tag/rain">Rain</a>',
        rules=overriding(BuiltInField.TAGS, FieldRule('a[href*="/tag/"]', many=True)),
    )

    assert article.tags == Extracted(("Flood", "Rain"), RULE)


async def test_a_rule_for_many_authors_joins_them() -> None:
    article = await extract(
        "<i>Somchai</i><i>Malee</i>",
        rules=overriding(BuiltInField.AUTHOR, FieldRule("i", many=True)),
    )

    assert article.author == Extracted("Somchai, Malee", RULE)


async def test_a_rule_can_read_a_built_in_field_from_an_attribute() -> None:
    article = await extract(
        '<time datetime="2026-12-26T07:30Z">Today</time>',
        rules=overriding(BuiltInField.PUBLISHED_AT, FieldRule("time", attribute="datetime")),
    )

    assert article.published_at == Extracted(
        ArticleTime(datetime(2026, 12, 26, 7, 30, tzinfo=UTC), is_date_only=False), RULE
    )


async def test_a_custom_field_returns_the_first_value_by_default() -> None:
    article = await extract_custom(FieldRule("li"), "<li> </li><li>One</li><li>Two</li>")

    assert article.custom == {"topic": ("One",)}


async def test_a_custom_field_can_return_many_values() -> None:
    article = await extract_custom(
        FieldRule("li", many=True), "<li>One</li><li> </li><li>Two <b>bold</b></li>"
    )

    assert article.custom == {"topic": ("One", "Two bold")}


@pytest.mark.parametrize(
    ("attribute", "expected"), [("data-id", "7"), ("class", "big red")], ids=["one", "list"]
)
async def test_a_custom_field_can_come_from_an_attribute(attribute: str, expected: str) -> None:
    article = await extract_custom(
        FieldRule("b", attribute=attribute), '<b class="big red" data-id="7">Text</b>'
    )

    assert article.custom == {"topic": (expected,)}


@pytest.mark.parametrize("field", list(BuiltInField))
async def test_a_rule_that_matches_nothing_warns_and_falls_back(field: BuiltInField) -> None:
    page = news_article(
        headline="Other",
        description="Other description",
        datePublished="2020-01-01",
        dateModified="2020-01-01",
        author="Other",
        articleSection="Other",
        keywords="other",
        image="/other.jpg",
    )

    article = await extract(page, rules=overriding(field, FieldRule(".missing")))

    assert getattr(article, field).source == JSON_LD
    assert article.warnings == (
        RuleWarning(field, f"The rule for '{field}' found no value on the page"),
    )


async def test_a_rule_whose_value_cannot_be_used_warns_and_falls_back() -> None:
    article = await extract(
        meta("article:published_time", "2026-12-26T01:00Z"),
        "<time>Yesterday</time>",
        rules=overriding(BuiltInField.PUBLISHED_AT, FieldRule("time")),
    )

    assert article.published_at == Extracted(
        ArticleTime(datetime(2026, 12, 26, 1, tzinfo=UTC), is_date_only=False), FieldSource.META
    )
    assert article.warnings == (
        RuleWarning(
            "published_at", "The rule for 'published_at' matched, but its value can't be used"
        ),
    )


async def test_a_rule_whose_value_cannot_be_used_warns_when_no_other_source_has_the_field() -> None:
    article = await extract(
        "<time>Yesterday</time>",
        rules=overriding(BuiltInField.PUBLISHED_AT, FieldRule("time")),
    )

    assert article.published_at is None
    assert article.warnings == (
        RuleWarning(
            "published_at", "The rule for 'published_at' matched, but its value can't be used"
        ),
    )


async def test_a_custom_rule_that_matches_nothing_warns_and_has_no_value() -> None:
    article = await extract_custom(FieldRule("b", attribute="data-id"), "<b>Text</b>")

    assert article.custom == {}
    assert article.warnings == (
        RuleWarning("topic", "The rule for 'topic' found no value on the page"),
    )


async def test_a_page_still_fails_without_a_title_when_its_rule_matches_nothing() -> None:
    with pytest.raises(CrawlError) as failure:
        await extract(title="", rules=overriding(BuiltInField.TITLE, FieldRule("h1")))

    assert failure.value.kind == FailureKind.MISSING_TITLE


async def test_long_custom_values_are_cut_at_1000_characters() -> None:
    article = await extract_custom(
        FieldRule("p", many=True), f"<p>{'a' * 1000}</p><p>{'b' * 1001}</p>"
    )

    assert article.custom == {"topic": ("a" * 1000, "b" * 1000)}


async def test_a_long_custom_value_is_not_cut_through_a_thai_vowel() -> None:
    article = await extract_custom(FieldRule("p"), f"<p>{'ก' * 999}กา</p>")

    assert article.custom == {"topic": ("ก" * 999,)}


async def test_a_custom_field_has_at_most_50_values() -> None:
    items = "".join(f"<li>{number}</li>" for number in range(60))

    article = await extract_custom(FieldRule("li", many=True), items)

    assert article.custom == {"topic": tuple(str(number) for number in range(50))}


@pytest.mark.parametrize(
    "field", [BuiltInField.TITLE, BuiltInField.AUTHOR, BuiltInField.SECTION, BuiltInField.TAGS]
)
async def test_a_broad_rule_for_a_built_in_field_cannot_return_a_full_article(
    field: BuiltInField,
) -> None:
    article = await extract(
        f"<article>{'a' * 5000}</article>", rules=overriding(field, FieldRule("article"))
    )

    value = getattr(article, field).value
    assert value in ("a" * 1000, ("a" * 1000,))


async def test_a_broad_rule_on_a_deeply_nested_page_still_finishes() -> None:
    article = await extract_custom(FieldRule("div", many=True), "<div>" * 20_000)

    assert article.custom == {}


async def test_changed_rules_are_applied_without_another_request() -> None:
    internet = FakeInternet()
    internet.add_site("www.news.example")
    internet.add_page(
        LINK,
        Reply(body=b"<title>Title</title><h1>Heading</h1>", headers={"Content-Type": "text/html"}),
    )
    crawler = internet.crawler()
    page = await crawler.fetch_article(ArticleLink(LINK))

    before = crawler.extract(page, SourceRules())
    after = crawler.extract(page, overriding(BuiltInField.TITLE, FieldRule("title")))

    assert before.title == Extracted("Heading", FieldSource.PAGE)
    assert after.title == Extracted("Title", RULE)
    assert len(internet.requested(LINK)) == 1
