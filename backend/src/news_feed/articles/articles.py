import json
import sqlite3
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import NamedTuple

from news_feed.articles.cursors import Position, to_cursor, to_position
from news_feed.articles.links import comparable_link, is_web_link
from news_feed.articles.models import (
    Article,
    ArticleIdentity,
    ArticlePage,
    ArticleQuery,
    ArticleTime,
    InvalidArticleError,
    InvalidQueryError,
    NewArticle,
    SourceRef,
)
from news_feed.articles.sort_time import sort_time
from news_feed.database import Database

MAX_LIMIT = 100


class Condition(NamedTuple):
    sql: str
    values: tuple[str | int, ...]


class Articles:
    def __init__(self, database: Database, now: Callable[[], datetime]) -> None:
        self._database = database
        self._now = now

    def put_source(self, source: SourceRef) -> None:
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO article_sources (id, name) VALUES (?, ?)"
                " ON CONFLICT (id) DO UPDATE SET name = excluded.name",
                (source.id, source.name),
            )

    def list_sources(self) -> list[SourceRef]:
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT id, name FROM article_sources ORDER BY name COLLATE NOCASE, id"
            )
            return [SourceRef(id, name) for id, name in rows]

    def save(self, source_id: int, articles: Sequence[NewArticle]) -> int:
        first_seen = self._now()
        with self._database.transaction() as connection:
            return sum(
                _add_if_new(connection, source_id, article, first_seen) for article in articles
            )

    def unseen(self, links: Sequence[ArticleIdentity]) -> list[ArticleIdentity]:
        with self._database.transaction() as connection:
            return [link for link in links if not _is_known(connection, link)]

    def list_articles(self, query: ArticleQuery) -> ArticlePage:
        if not 1 <= query.limit <= MAX_LIMIT:
            raise InvalidQueryError(f"The limit must be from 1 to {MAX_LIMIT}, not {query.limit}.")
        conditions = _conditions(query)
        with self._database.transaction() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT articles.*, article_sources.name AS source_name"
                " FROM articles JOIN article_sources ON article_sources.id = articles.source_id"
                f" WHERE {' AND '.join(['TRUE', *(condition.sql for condition in conditions)])}"
                " ORDER BY sort_time DESC, articles.id DESC LIMIT ?",
                [
                    *(value for condition in conditions for value in condition.values),
                    query.limit + 1,
                ],
            ).fetchall()
        listed = rows[: query.limit]
        has_more = len(rows) > query.limit
        return ArticlePage(
            articles=tuple(_to_article(row) for row in listed),
            next_cursor=to_cursor(_position_of(listed[-1])) if has_more else None,
        )


def _conditions(query: ArticleQuery) -> list[Condition]:
    conditions = []
    if query.source_id is not None:
        conditions.append(Condition("source_id = ?", (query.source_id,)))
    if query.tag is not None:
        has_tag = "(section = ? OR EXISTS (SELECT 1 FROM json_each(tags) WHERE value = ?))"
        conditions.append(Condition(has_tag, (query.tag, query.tag)))
    if query.since is not None:
        conditions.append(Condition("sort_time >= ?", (_to_text(query.since),)))
    if query.until is not None:
        conditions.append(Condition("sort_time < ?", (_to_text(query.until),)))
    if query.cursor is not None:
        position = to_position(query.cursor)
        is_after = "(sort_time, articles.id) < (?, ?)"
        conditions.append(Condition(is_after, (position.sort_time, position.article_id)))
    return conditions


def _position_of(row: sqlite3.Row) -> Position:
    return Position(row["sort_time"], row["id"])


def _is_known(connection: sqlite3.Connection, article: ArticleIdentity) -> bool:
    links = _comparable_links(article.url, article.canonical_url)
    return any(
        connection.execute("SELECT 1 FROM article_links WHERE link = ?", (link,)).fetchone()
        for link in links
    )


def _add_if_new(
    connection: sqlite3.Connection, source_id: int, article: NewArticle, first_seen: datetime
) -> bool:
    if not is_web_link(article.url):
        raise InvalidArticleError(
            f"An article link must start with http:// or https://, not {article.url!r}."
        )
    canonical_url = _web_link_or_none(article.canonical_url)
    published, updated = article.published_at, article.updated_at
    values = {
        "source_id": source_id,
        "url": article.url,
        "canonical_url": canonical_url,
        "title": article.title,
        "excerpt": article.excerpt,
        "published_at": _to_text(published.at) if published else None,
        "published_is_date_only": published.is_date_only if published else None,
        "updated_at": _to_text(updated.at) if updated else None,
        "updated_is_date_only": updated.is_date_only if updated else None,
        "author": article.author,
        "section": article.section,
        "tags": json.dumps(article.tags, ensure_ascii=False),
        "image_url": _web_link_or_none(article.image_url),
        "custom": json.dumps(dict(article.custom), ensure_ascii=False),
        "first_seen_at": _to_text(first_seen),
        "sort_time": _to_text(sort_time(published, first_seen)),
    }
    inserted = connection.execute(
        f"INSERT INTO articles ({', '.join(values)})"
        f" SELECT {', '.join(f':{name}' for name in values)}"
        " WHERE NOT EXISTS (SELECT 1 FROM article_links WHERE link = :identity)",
        values | {"identity": comparable_link(canonical_url or article.url)},
    )
    is_new = inserted.rowcount == 1
    if is_new:
        connection.execute(
            "INSERT INTO article_raw_metadata (article_id, raw_metadata) VALUES (?, ?)",
            (inserted.lastrowid, article.raw_metadata),
        )
    connection.executemany(
        "INSERT OR IGNORE INTO article_links (link) VALUES (?)",
        [(link,) for link in _comparable_links(article.url, canonical_url)],
    )
    return is_new


def _comparable_links(url: str, canonical_url: str | None) -> list[str]:
    return [comparable_link(link) for link in (url, canonical_url) if link]


def _to_article(row: sqlite3.Row) -> Article:
    return Article(
        id=row["id"],
        source=SourceRef(row["source_id"], row["source_name"]),
        url=row["url"],
        canonical_url=row["canonical_url"],
        title=row["title"],
        excerpt=row["excerpt"],
        published_at=_to_article_time(row["published_at"], row["published_is_date_only"]),
        updated_at=_to_article_time(row["updated_at"], row["updated_is_date_only"]),
        author=row["author"],
        section=row["section"],
        tags=tuple(json.loads(row["tags"])),
        image_url=row["image_url"],
        custom={name: tuple(values) for name, values in json.loads(row["custom"]).items()},
        first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
    )


def _to_article_time(at: str | None, is_date_only: int | None) -> ArticleTime | None:
    return ArticleTime(datetime.fromisoformat(at), bool(is_date_only)) if at else None


def _to_text(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="microseconds")


def _web_link_or_none(url: str | None) -> str | None:
    return url if url and is_web_link(url) else None
