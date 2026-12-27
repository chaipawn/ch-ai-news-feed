from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from soupsieve import SelectorSyntaxError


class InvalidRuleError(ValueError):
    pass


class BuiltInField(StrEnum):
    TITLE = "title"
    EXCERPT = "excerpt"
    PUBLISHED_AT = "published_at"
    UPDATED_AT = "updated_at"
    AUTHOR = "author"
    SECTION = "section"
    TAGS = "tags"
    IMAGE_URL = "image_url"


@dataclass(frozen=True)
class FieldRule:
    selector: str
    attribute: str | None = None
    many: bool = False

    def __post_init__(self) -> None:
        try:
            BeautifulSoup("", "lxml").css.compile(self.selector)
        except SelectorSyntaxError as error:
            raise InvalidRuleError(f"Invalid CSS selector {self.selector!r}: {error}") from error


@dataclass(frozen=True)
class SourceRules:
    article_links: FieldRule | None = None
    overrides: Mapping[BuiltInField, FieldRule] = field(default_factory=dict)
    custom: Mapping[str, FieldRule] = field(default_factory=dict)
    timezone: str = "Asia/Bangkok"

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError, OSError) as error:
            raise InvalidRuleError(f"Unknown time zone {self.timezone!r}") from error
