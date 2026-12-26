from dataclasses import dataclass
from enum import StrEnum


class FailureKind(StrEnum):
    BLOCKED_ADDRESS = "blocked_address"
    ROBOTS_DISALLOWED = "robots_disallowed"
    TIMEOUT = "timeout"
    UNREACHABLE = "unreachable"
    HTTP_ERROR = "http_error"
    TOO_LARGE = "too_large"
    NOT_PARSEABLE = "not_parseable"


class CrawlError(Exception):
    def __init__(
        self,
        kind: FailureKind,
        message: str,
        status: int | None = None,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.retry_after_seconds = retry_after_seconds

    def copy(self) -> CrawlError:
        return CrawlError(self.kind, str(self), self.status, self.retry_after_seconds)


@dataclass(frozen=True)
class ArticleLink:
    url: str


@dataclass(frozen=True)
class ArticlePage:
    link: ArticleLink
    url: str
    content: bytes
