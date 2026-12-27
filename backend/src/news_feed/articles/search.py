from typing import NamedTuple

from news_feed.articles.cursors import to_position
from news_feed.articles.models import ArticleQuery, InvalidQueryError, NewArticle
from news_feed.articles.sort_time import time_as_text

MAX_TEXT_LENGTH = 500
SHORTEST_INDEXED_WORD = 3


class Condition(NamedTuple):
    sql: str
    values: tuple[str | int, ...]


def searchable_text(article: NewArticle) -> str:
    fields = (article.title, article.excerpt, *article.tags, article.section)
    return "\n".join(field for field in fields if field)


def conditions_for(query: ArticleQuery) -> list[Condition]:
    conditions = []
    if len(query.text) > MAX_TEXT_LENGTH:
        raise InvalidQueryError(f"The search text can have at most {MAX_TEXT_LENGTH} characters.")
    if words := query.text.replace("\0", " ").split():
        conditions.append(_contains_every(words))
    if query.source_id is not None:
        conditions.append(Condition("source_id = ?", (query.source_id,)))
    if query.tag is not None:
        has_tag = "(section = ? OR EXISTS (SELECT 1 FROM json_each(tags) WHERE value = ?))"
        conditions.append(Condition(has_tag, (query.tag, query.tag)))
    if query.since is not None:
        conditions.append(Condition("sort_time >= ?", (time_as_text(query.since),)))
    if query.until is not None:
        conditions.append(Condition("sort_time < ?", (time_as_text(query.until),)))
    if query.cursor is not None:
        position = to_position(query.cursor)
        is_after = "(sort_time, articles.id) < (?, ?)"
        conditions.append(Condition(is_after, (position.sort_time, position.article_id)))
    return conditions


def _contains_every(words: list[str]) -> Condition:
    indexed = [_quoted(word) for word in words if len(word) >= SHORTEST_INDEXED_WORD]
    short = [_like_pattern(word) for word in words if len(word) < SHORTEST_INDEXED_WORD]
    matches = ["article_search MATCH ?"] * bool(indexed) + [r"text LIKE ? ESCAPE '\'"] * len(short)
    return Condition(
        f"articles.id IN (SELECT rowid FROM article_search WHERE {' AND '.join(matches)})",
        (*([" ".join(indexed)] if indexed else []), *short),
    )


def _quoted(word: str) -> str:
    return '"' + word.replace('"', '""') + '"'


def _like_pattern(word: str) -> str:
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
