from datetime import UTC, datetime

import pytest

from crawler.article_pages import extract, meta, news_article
from news_feed.crawler import ArticleTime, Extracted, FieldSource, SourceRules

JSON_LD = FieldSource.JSON_LD
META = FieldSource.META


def at(*parts: int) -> ArticleTime:
    return ArticleTime(datetime(*parts, tzinfo=UTC), is_date_only=False)


def on_day_starting(*parts: int) -> ArticleTime:
    return ArticleTime(datetime(*parts, tzinfo=UTC), is_date_only=True)


async def published(text: str, timezone: str = "Asia/Bangkok") -> ArticleTime | None:
    article = await extract(news_article(datePublished=text), rules=SourceRules(timezone=timezone))
    return article.published_at.value if article.published_at else None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-12-26T14:30:15+07:00", at(2026, 12, 26, 7, 30, 15)),
        ("2026-12-26T14:30:15+0700", at(2026, 12, 26, 7, 30, 15)),
        ("2026-12-26T14:30:15Z", at(2026, 12, 26, 14, 30, 15)),
        ("2026-12-26 14:30", at(2026, 12, 26, 7, 30)),
        ("Sat, 26 Dec 2026 14:30:15 +0700", at(2026, 12, 26, 7, 30, 15)),
        ("Sat, 26 Dec 2026 14:30:15 GMT", at(2026, 12, 26, 14, 30, 15)),
        ("Sat, 26 Dec 2026 14:30:15 -0000", at(2026, 12, 26, 14, 30, 15)),
        ("26 Dec 2026 14:30", at(2026, 12, 26, 7, 30)),
        ("26 ธ.ค. 2569 14:30", at(2026, 12, 26, 7, 30)),
        ("26 ธ.ค. 2569 14:30:15 น.", at(2026, 12, 26, 7, 30, 15)),
        ("26 ธันวาคม 2569 - 14.30 น.", at(2026, 12, 26, 7, 30)),
        ("26 ธ.ค. 2026, 14:30", at(2026, 12, 26, 7, 30)),
        ("วันเสาร์ที่ 26 ธันวาคม พ.ศ. 2569 เวลา 14.30 น.", at(2026, 12, 26, 7, 30)),
        ("26 ธันวาคม ค.ศ. 2026 เวลา 14:30 น.", at(2026, 12, 26, 7, 30)),
        ("๒๖ ธ.ค. ๒๕๖๙ ๑๔:๓๐ น.", at(2026, 12, 26, 7, 30)),
    ],
)
async def test_reads_a_date_with_a_time_as_utc(text: str, expected: ArticleTime) -> None:
    assert await published(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "2026-12-26",
        "26 ธ.ค. 2569",
        "26 ธค 2569",
        "26ธ.ค.2569",
        "26 ธันวาคม 2569",
        "26 ธันวาคม 2026",
        "๒๖ ธันวาคม ๒๕๖๙",
    ],
)
async def test_a_date_without_a_time_is_the_start_of_that_day_in_the_source_zone(
    text: str,
) -> None:
    assert await published(text) == on_day_starting(2026, 12, 25, 17)


@pytest.mark.parametrize(
    ("names", "month"),
    [
        (("มกราคม", "ม.ค."), 1),
        (("กุมภาพันธ์", "ก.พ."), 2),
        (("มีนาคม", "มี.ค."), 3),
        (("เมษายน", "เม.ย."), 4),
        (("พฤษภาคม", "พ.ค."), 5),
        (("มิถุนายน", "มิ.ย."), 6),
        (("กรกฎาคม", "ก.ค."), 7),
        (("สิงหาคม", "ส.ค."), 8),
        (("กันยายน", "ก.ย."), 9),
        (("ตุลาคม", "ต.ค."), 10),
        (("พฤศจิกายน", "พ.ย."), 11),
        (("ธันวาคม", "ธ.ค."), 12),
    ],
)
async def test_reads_full_and_short_thai_months(names: tuple[str, str], month: int) -> None:
    for name in names:
        assert await published(f"15 {name} 2569", timezone="UTC") == on_day_starting(
            2026, month, 15
        )


async def test_a_time_without_a_zone_uses_the_source_zone() -> None:
    assert await published("2026-12-26T14:30", timezone="Asia/Tokyo") == at(2026, 12, 26, 5, 30)
    assert await published("2026-07-01T14:30", timezone="Europe/London") == at(2026, 7, 1, 13, 30)


async def test_a_time_with_a_zone_ignores_the_source_zone() -> None:
    assert await published("2026-12-26T14:30+07:00", timezone="Asia/Tokyo") == at(
        2026, 12, 26, 7, 30
    )


@pytest.mark.parametrize(
    "text",
    [
        "yesterday",
        "2026-02-30",
        "2026-12-26T25:00",
        "Mon, 31 Feb 2026 10:00:00 +0700",
        "26 Dec 2026 14:30 +9999999999999",
        "0001-01-01",
        "0000-00-00 00:00:00",
        "30 ก.พ. 2569",
        "26 ธ.ค. 2569 25:00",
        "26 ก.ก. 2569",
        "126 ธ.ค. 2569",
        "26 ธ.ค. 25690",
    ],
)
async def test_an_unreadable_or_impossible_date_falls_back_to_the_next_source(text: str) -> None:
    article = await extract(
        news_article(datePublished=text, dateModified=text),
        meta("article:published_time", "2026-12-26T07:30Z"),
        meta("article:modified_time", "2026-12-26T08:30Z"),
    )

    assert article.published_at == Extracted(at(2026, 12, 26, 7, 30), META)
    assert article.updated_at == Extracted(at(2026, 12, 26, 8, 30), META)


async def test_times_use_json_ld_then_meta() -> None:
    tags = meta("article:published_time", "2026-12-26T01:00Z") + meta(
        "article:modified_time", "2026-12-26T02:00Z"
    )
    structured = news_article(datePublished="2026-12-26T03:00Z", dateModified="2026-12-26T04:00Z")

    both = await extract(structured, tags)
    only_meta = await extract(tags)

    assert both.published_at == Extracted(at(2026, 12, 26, 3), JSON_LD)
    assert both.updated_at == Extracted(at(2026, 12, 26, 4), JSON_LD)
    assert only_meta.published_at == Extracted(at(2026, 12, 26, 1), META)
    assert only_meta.updated_at == Extracted(at(2026, 12, 26, 2), META)


@pytest.mark.parametrize("name", ["date", "pubdate"])
async def test_reads_the_publish_time_from_a_standard_meta_name(name: str) -> None:
    article = await extract(f'<meta name="{name}" content="2026-12-26T01:00Z">')

    assert article.published_at == Extracted(at(2026, 12, 26, 1), META)


async def test_reads_the_update_time_from_open_graph() -> None:
    article = await extract(meta("og:updated_time", "2026-12-26T01:00Z"))

    assert article.updated_at == Extracted(at(2026, 12, 26, 1), META)


async def test_a_page_without_dates_has_no_times() -> None:
    article = await extract()

    assert article.published_at is None
    assert article.updated_at is None
