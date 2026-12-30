from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from news_feed.articles.models import ArticleTime

BANGKOK = ZoneInfo("Asia/Bangkok")


def sort_time(published: ArticleTime | None, first_seen: datetime) -> datetime:
    if published is None or published.at > first_seen:
        return first_seen
    if published.is_date_only and _day_in_bangkok(published.at) == _day_in_bangkok(first_seen):
        return first_seen
    return published.at


def time_as_text(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="microseconds")


def _day_in_bangkok(at: datetime) -> date:
    return at.astimezone(BANGKOK).date()
