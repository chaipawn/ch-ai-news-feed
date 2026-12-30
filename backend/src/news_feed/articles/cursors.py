import re
from base64 import b64decode, urlsafe_b64encode
from dataclasses import dataclass
from zlib import crc32

from news_feed.articles.models import InvalidCursorError

CURSOR_TEXT = re.compile(
    r"(\d{1,18}) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}\+00:00) [0-9a-f]{8}", flags=re.ASCII
)


@dataclass(frozen=True)
class Position:
    sort_time: str
    article_id: int


def to_cursor(position: Position) -> str:
    text = f"{position.article_id} {position.sort_time}"
    return urlsafe_b64encode(f"{text} {crc32(text.encode()):08x}".encode()).decode()


def to_position(cursor: str) -> Position:
    try:
        text = b64decode(cursor, altchars="-_", validate=True).decode()
    except ValueError:
        text = ""
    match = CURSOR_TEXT.fullmatch(text)
    position = Position(sort_time=match[2], article_id=int(match[1])) if match else None
    if position is None or to_cursor(position) != cursor:
        raise InvalidCursorError(
            "The cursor must be the next_cursor of an earlier page, unchanged."
        )
    return position
