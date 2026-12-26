from dataclasses import dataclass
from enum import StrEnum


class FailureKind(StrEnum):
    BLOCKED_ADDRESS = "blocked_address"
    UNREACHABLE = "unreachable"
    HTTP_ERROR = "http_error"


class CrawlError(Exception):
    def __init__(self, kind: FailureKind, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


@dataclass(frozen=True)
class ArticleLink:
    url: str


@dataclass(frozen=True)
class ArticlePage:
    link: ArticleLink
    url: str
    content: bytes
