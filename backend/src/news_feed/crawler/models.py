from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from news_feed.crawler.pacing import MAX_WAIT_SECONDS
from news_feed.crawler.rules import BuiltInField


class FailureKind(StrEnum):
    BLOCKED_ADDRESS = "blocked_address"
    ROBOTS_DISALLOWED = "robots_disallowed"
    TIMEOUT = "timeout"
    UNREACHABLE = "unreachable"
    HTTP_ERROR = "http_error"
    TOO_LARGE = "too_large"
    NOT_PARSEABLE = "not_parseable"
    MISSING_TITLE = "missing_title"


class CrawlError(Exception):
    def __init__(
        self,
        kind: FailureKind,
        message: str,
        status: int | None = None,
        retry_after_seconds: float | None = None,
        host: str | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.retry_after_seconds = retry_after_seconds
        self.host = host

    @property
    def asks_for_long_wait(self) -> bool:
        return (self.retry_after_seconds or 0) > MAX_WAIT_SECONDS

    def copy(self) -> CrawlError:
        return CrawlError(self.kind, str(self), self.status, self.retry_after_seconds, self.host)


class FieldSource(StrEnum):
    RULE = "rule"
    JSON_LD = "json_ld"
    META = "meta"
    FEED = "feed"
    SITEMAP = "sitemap"
    PAGE = "page"


@dataclass(frozen=True)
class Extracted[T]:
    value: T
    source: FieldSource


@dataclass(frozen=True)
class Candidate:
    url: str
    is_listing_page: bool = False


@dataclass(frozen=True)
class ArticleLink:
    url: str
    metadata: Mapping[BuiltInField, Extracted[tuple[str, ...]]] = field(default_factory=dict)


@dataclass(frozen=True)
class ArticlePage:
    link: ArticleLink
    url: str
    content: bytes
    charset: str | None


@dataclass(frozen=True)
class ArticleTime:
    at: datetime
    is_date_only: bool


@dataclass(frozen=True)
class RuleWarning:
    field: str
    message: str


@dataclass(frozen=True)
class ExtractedArticle:
    url: str
    canonical_url: Extracted[str] | None
    title: Extracted[str]
    excerpt: Extracted[str] | None
    published_at: Extracted[ArticleTime] | None
    updated_at: Extracted[ArticleTime] | None
    author: Extracted[str] | None
    section: Extracted[str] | None
    tags: Extracted[tuple[str, ...]] | None
    image_url: Extracted[str] | None
    custom: Mapping[str, tuple[str, ...]]
    raw_metadata: str
    warnings: tuple[RuleWarning, ...]
