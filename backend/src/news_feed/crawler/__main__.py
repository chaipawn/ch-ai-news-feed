import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from news_feed.crawler import ArticleLink, Candidate, Crawler, CrawlError, SourceRules
from news_feed.crawler.pacing import MAX_WAIT_SECONDS

ARTICLES_TO_SHOW = 3


def main(arguments: Sequence[str] | None = None, crawler: Crawler | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m news_feed.crawler", description="Show what the crawler finds on a site"
    )
    parser.add_argument("url", help="any http or https address on the site")
    url = parser.parse_args(arguments).url
    try:
        found = asyncio.run(_try_site(crawler or Crawler(), url))
    except CrawlError as failure:
        print(f"{failure.kind}: {failure}", file=sys.stderr)
        return 1
    if not found["candidates"]:
        print(f"No feed or news sitemap found for {url}", file=sys.stderr)
        return 1
    print(json.dumps(found, ensure_ascii=False, indent=2, default=datetime.isoformat))
    return 0


async def _try_site(crawler: Crawler, url: str) -> dict[str, list[dict[str, object]]]:
    candidates = await crawler.discover(url)
    return {
        "candidates": [asdict(candidate) for candidate in candidates],
        "articles": await _read_articles(crawler, candidates[0]) if candidates else [],
    }


async def _read_articles(crawler: Crawler, candidate: Candidate) -> list[dict[str, object]]:
    rules = SourceRules()
    links = await crawler.list_articles(candidate, rules)
    articles: list[dict[str, object]] = []
    for link in links[:ARTICLES_TO_SHOW]:
        try:
            articles.append(await _read_article(crawler, link, rules))
        except CrawlError as failure:
            articles.append({"url": link.url, "error": failure.kind, "message": str(failure)})
            if (failure.retry_after_seconds or 0) > MAX_WAIT_SECONDS:
                break
    return articles


async def _read_article(
    crawler: Crawler, link: ArticleLink, rules: SourceRules
) -> dict[str, object]:
    article = crawler.extract(await crawler.fetch_article(link), rules)
    return asdict(article) | {"raw_metadata": json.loads(article.raw_metadata)}


if __name__ == "__main__":
    sys.exit(main())
