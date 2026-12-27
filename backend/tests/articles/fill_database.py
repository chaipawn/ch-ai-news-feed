"""Fill a database with made-up articles, to try the page or measure searches.

uv run python tests/articles/fill_database.py data/news-feed.db 200
"""

import random
import sys
from datetime import UTC, datetime, timedelta
from itertools import batched
from pathlib import Path

from news_feed.articles import Articles, ArticleTime, NewArticle, SourceRef
from news_feed.database import Database

SOURCES = [
    SourceRef(1, "Morning News (made up)"),
    SourceRef(2, "ข่าวเช้า (สมมติ)"),
    SourceRef(3, "Tech Daily (made up)"),
]
SUBJECTS = ["ธนาคารกลาง", "รัฐบาล", "นักวิจัย", "ตลาดหุ้น", "Central bank", "A small startup"]
ACTIONS = ["ประกาศ", "เลื่อน", "ทบทวน", "เปิดตัว", "announces", "reviews"]
TOPICS = ["ดอกเบี้ยนโยบาย", "งบประมาณปีหน้า", "แผนพลังงาน", "ระบบขนส่ง", "an AI model", "new rules"]
TAGS = ["เศรษฐกิจ", "การเมือง", "ดอกเบี้ย", "งบประมาณ", "AI", "Technology"]
SECTIONS = ["ธุรกิจ", "ข่าวเด่น", "World", None]
WORDS = [
    "ประชาชน",
    "โครงการ",
    "ภายใน",
    "ระยะเวลา",
    "คาดว่า",
    "เพิ่มขึ้น",
    "report",
    "according",
    "to",
    "the",
    "latest",
    "plan",
]
BATCH_SIZE = 1000


def made_up_article(number: int, choose: random.Random, now: datetime) -> NewArticle:
    published_at = now - timedelta(minutes=choose.randrange(365 * 24 * 60))
    return NewArticle(
        url=f"https://www.news.example/made-up/{number}",
        canonical_url=None,
        title=" ".join(choose.choice(part) for part in (SUBJECTS, ACTIONS, TOPICS)) + f" {number}",
        excerpt=" ".join(choose.choices(WORDS, k=30)),
        published_at=choose.choice([ArticleTime(published_at, is_date_only=False), None]),
        updated_at=None,
        author=choose.choice(["สมชาย ใจดี", "Jane Doe", None]),
        section=choose.choice(SECTIONS),
        tags=tuple(choose.sample(TAGS, k=choose.randrange(4))),
        image_url=None,
        custom=choose.choice([{}, {"Place": ("Bangkok", "เชียงใหม่")}]),
        raw_metadata="{}",
    )


def fill(path: Path, count: int) -> None:
    now = datetime.now(UTC)
    choose = random.Random(count)
    path.parent.mkdir(parents=True, exist_ok=True)
    articles = Articles(Database(path), lambda: now)
    for source in SOURCES:
        articles.put_source(source)
    made_up = (made_up_article(number, choose, now) for number in range(count))
    added = sum(
        articles.save(choose.choice(SOURCES).id, batch)
        for batch in batched(made_up, BATCH_SIZE, strict=False)
    )
    print(f"Added {added} made-up articles to {path}")


if __name__ == "__main__":
    fill(Path(sys.argv[1]), int(sys.argv[2]))
