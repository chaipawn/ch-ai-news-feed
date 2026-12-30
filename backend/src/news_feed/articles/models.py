from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

DEFAULT_LIMIT = 30
MAX_LIMIT = 100


class InvalidArticleError(ValueError):
    pass


class InvalidQueryError(ValueError):
    pass


class InvalidCursorError(InvalidQueryError):
    pass


@dataclass(frozen=True)
class SourceRef:
    id: int
    name: str


@dataclass(frozen=True)
class ArticleTime:
    at: datetime
    is_date_only: bool


@dataclass(frozen=True)
class ArticleIdentity:
    url: str
    canonical_url: str | None = None


@dataclass(frozen=True)
class NewArticle:
    url: str
    canonical_url: str | None
    title: str
    excerpt: str | None
    published_at: ArticleTime | None
    updated_at: ArticleTime | None
    author: str | None
    section: str | None
    tags: tuple[str, ...]
    image_url: str | None
    custom: Mapping[str, tuple[str, ...]]
    raw_metadata: str


@dataclass(frozen=True)
class Article:
    id: int
    source: SourceRef
    url: str
    canonical_url: str | None
    title: str
    excerpt: str | None
    published_at: ArticleTime | None
    updated_at: ArticleTime | None
    author: str | None
    section: str | None
    tags: tuple[str, ...]
    image_url: str | None
    custom: Mapping[str, tuple[str, ...]]
    first_seen_at: datetime


@dataclass(frozen=True)
class ArticleQuery:
    source_ids: tuple[int, ...] | None = None
    text: str = ""
    tag: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    limit: int = DEFAULT_LIMIT
    cursor: str | None = None


@dataclass(frozen=True)
class ArticlePage:
    articles: tuple[Article, ...]
    next_cursor: str | None
