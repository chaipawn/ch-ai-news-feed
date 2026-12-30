from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from news_feed.articles import BANGKOK, InvalidQueryError

TODAY = "today"


@dataclass(frozen=True)
class Days:
    first: date
    last: date

    @property
    def since(self) -> datetime:
        return _midnight(self.first)

    @property
    def until(self) -> datetime:
        return _midnight(self.last + timedelta(days=1))


def to_days(first_day: str | None, last_day: str | None, now: datetime) -> Days | None:
    if first_day is None:
        if last_day is not None:
            raise InvalidQueryError(f"Give a first day as well as the last day, {last_day}.")
        return None
    first = _to_date(first_day, now)
    last = first if last_day is None else _to_date(last_day, now)
    if first > last:
        raise InvalidQueryError(f"The first day, {first}, is after the last day, {last}.")
    return Days(first, last)


def _to_date(text: str, now: datetime) -> date:
    if text == TODAY:
        return now.astimezone(BANGKOK).date()
    try:
        day = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        day = None
    if day is None or day == date.max or day.isoformat() != text:
        raise InvalidQueryError(
            f"{text} is not a valid day. Use {TODAY} or a date like 2026-12-30."
        )
    return day


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), BANGKOK)
