import re
from base64 import b64decode, urlsafe_b64encode
from dataclasses import dataclass

from news_feed.articles.models import InvalidQueryError

CURSOR_TEXT = re.compile(
    r"(\d{1,18}) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}\+00:00)", flags=re.ASCII
)


@dataclass(frozen=True)
class Position:
    sort_time: str
    article_id: int


def to_cursor(position: Position) -> str:
    return urlsafe_b64encode(f"{position.article_id} {position.sort_time}".encode()).decode()


def to_position(cursor: str) -> Position:
    try:
        text = b64decode(cursor, altchars="-_", validate=True).decode()
    except ValueError:
        text = ""
    match = CURSOR_TEXT.fullmatch(text)
    if match is None:
        raise InvalidQueryError("The cursor must be the next_cursor of an earlier page, unchanged.")
    return Position(sort_time=match[2], article_id=int(match[1]))
