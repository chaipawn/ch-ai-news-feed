"""Saves the made-up articles that a scenario describes."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from itertools import count
from pathlib import Path
from typing import TypedDict, Unpack
from zoneinfo import ZoneInfo

from articles.made_up_articles import ARTICLE, FakeClock
from news_feed.articles import Articles, ArticleTime, NewArticle, SourceRef
from news_feed.database import Database

BANGKOK = ZoneInfo("Asia/Bangkok")
ANY_SOURCE = "Any Source"


def bangkok_time(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=BANGKOK)


def published(text: str) -> ArticleTime:
    return ArticleTime(bangkok_time(text), is_date_only=len(text) == len("2026-12-30"))


class Details(TypedDict, total=False):
    url: str
    title: str
    excerpt: str
    published_at: ArticleTime
    author: str
    section: str
    tags: tuple[str, ...]
    custom: Mapping[str, tuple[str, ...]]


class Newsroom:
    def __init__(self, database_path: Path) -> None:
        self._clock = FakeClock()
        self._articles = Articles(Database(database_path), self._clock.now)
        self._numbers = count(1)
        self._source_ids: dict[str, int] = {}

    def add_source(self, name: str) -> int:
        source = SourceRef(next(self._numbers), name)
        self._articles.put_source(source)
        self._source_ids[name] = source.id
        return source.id

    def add_article(
        self,
        source: str = ANY_SOURCE,
        source_id: int | None = None,
        found: str | None = None,
        **details: Unpack[Details],
    ) -> None:
        article = self._article(details)
        self._clock.time = self._found_time(article, found)
        saved_under = source_id or self._source_ids.get(source) or self.add_source(source)
        assert self._articles.save(saved_under, [article]) == 1

    def _article(self, details: Details) -> NewArticle:
        number = next(self._numbers)
        any_article = replace(
            ARTICLE, url=f"https://www.news.example/{number}", title=f"Article {number}"
        )
        return replace(any_article, **details)

    def _found_time(self, article: NewArticle, found: str | None) -> datetime:
        if found:
            return bangkok_time(found)
        return article.published_at.at if article.published_at else self._clock.time
