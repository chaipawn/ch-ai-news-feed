import re
from datetime import UTC, date, datetime, time
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from news_feed.crawler.models import ArticleTime

THAI_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            ("มกราคม", "มค"),
            ("กุมภาพันธ์", "กพ"),
            ("มีนาคม", "มีค"),
            ("เมษายน", "เมย"),
            ("พฤษภาคม", "พค"),
            ("มิถุนายน", "มิย"),
            ("กรกฎาคม", "กค"),
            ("สิงหาคม", "สค"),
            ("กันยายน", "กย"),
            ("ตุลาคม", "ตค"),
            ("พฤศจิกายน", "พย"),
            ("ธันวาคม", "ธค"),
        ),
        start=1,
    )
    for name in names
}
THAI_DATE = re.compile(
    r"(?<!\d)(?P<day>\d{1,2})\s*"
    r"(?P<month>[ก-๎.]{2,12}?)\s*"
    r"(?:[พค]\.?\s?ศ\.?\s*)?"
    r"(?P<year>\d{4})(?!\d)"
    r"(?:[\s,|–-]*(?:เวลา\s*)?(?P<hour>\d{1,2})[:.](?P<minute>\d{2})(?:[:.](?P<second>\d{2}))?)?"
)
BUDDHIST_ERA_OFFSET = 543
FIRST_YEAR_READ_AS_BUDDHIST_ERA = 2400


def parse_article_time(text: str, timezone: ZoneInfo) -> ArticleTime | None:
    for parse in (_parse_iso_8601, _parse_rfc_822, _parse_thai):
        try:
            parsed = parse(text)
            if parsed is not None:
                return _in_utc(parsed, timezone)
        except ValueError, OverflowError:
            continue
    return None


def _in_utc(parsed: date | datetime, timezone: ZoneInfo) -> ArticleTime:
    if not isinstance(parsed, datetime):
        start_of_day = datetime.combine(parsed, time(), timezone)
        return ArticleTime(start_of_day.astimezone(UTC), is_date_only=True)
    zoned = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone)
    return ArticleTime(zoned.astimezone(UTC), is_date_only=False)


def _parse_iso_8601(text: str) -> date | datetime:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return datetime.fromisoformat(text)


def _parse_rfc_822(text: str) -> datetime:
    parsed = parsedate_to_datetime(text)
    return parsed.replace(tzinfo=UTC) if text.endswith("-0000") else parsed


def _parse_thai(text: str) -> date | datetime | None:
    match = THAI_DATE.search(text)
    month = THAI_MONTHS.get(match["month"].replace(".", "")) if match else None
    if match is None or month is None:
        return None
    year = int(match["year"])
    if year >= FIRST_YEAR_READ_AS_BUDDHIST_ERA:
        year -= BUDDHIST_ERA_OFFSET
    day = date(year, month, int(match["day"]))
    if match["hour"] is None:
        return day
    return datetime.combine(
        day, time(int(match["hour"]), int(match["minute"]), int(match["second"] or 0))
    )
