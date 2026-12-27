import json
import sqlite3
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from urllib.parse import urlsplit

from news_feed.articles.models import (
    Article,
    ArticlePage,
    ArticleQuery,
    ArticleTime,
    InvalidArticleError,
    NewArticle,
    SourceRef,
)
from news_feed.articles.sort_time import sort_time
from news_feed.database import Database

PAGE_SIZE = 30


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
            for article in articles:
                _insert(connection, source_id, article, first_seen)
        return len(articles)

    def list_articles(self, query: ArticleQuery) -> ArticlePage:
        with self._database.transaction() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT articles.*, article_sources.name AS source_name"
                " FROM articles JOIN article_sources ON article_sources.id = articles.source_id"
                " ORDER BY sort_time DESC, articles.id DESC LIMIT ?",
                (PAGE_SIZE,),
            )
            return ArticlePage(tuple(_to_article(row) for row in rows))


def _insert(
    connection: sqlite3.Connection, source_id: int, article: NewArticle, first_seen: datetime
) -> None:
    if not _is_web_link(article.url):
        raise InvalidArticleError(
            f"An article link must start with http:// or https://, not {article.url!r}."
        )
    published, updated = article.published_at, article.updated_at
    values = {
        "source_id": source_id,
        "url": article.url,
        "canonical_url": _web_link_or_none(article.canonical_url),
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
    article_id = connection.execute(
        f"INSERT INTO articles ({', '.join(values)}) VALUES ({', '.join(f':{v}' for v in values)})",
        values,
    ).lastrowid
    connection.execute(
        "INSERT INTO article_raw_metadata (article_id, raw_metadata) VALUES (?, ?)",
        (article_id, article.raw_metadata),
    )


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
    return url if url and _is_web_link(url) else None


def _is_web_link(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)
