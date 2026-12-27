from dataclasses import dataclass
from datetime import UTC, datetime

from news_feed.articles import NewArticle, SourceRef

SOURCE = SourceRef(1, "Morning News")

ARTICLE = NewArticle(
    url="https://www.news.example/a/1",
    canonical_url=None,
    title="Any title",
    excerpt=None,
    published_at=None,
    updated_at=None,
    author=None,
    section=None,
    tags=(),
    image_url=None,
    custom={},
    raw_metadata="{}",
)


@dataclass
class FakeClock:
    time: datetime = datetime(2026, 12, 26, 12, tzinfo=UTC)

    def now(self) -> datetime:
        return self.time
