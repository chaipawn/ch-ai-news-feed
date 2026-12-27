import json

from crawler.fake_internet import FakeInternet, Reply
from news_feed.crawler import ArticleLink, ExtractedArticle, SourceRules

LINK = "https://www.news.example/a/1"


async def extract_bytes(
    body: bytes, content_type: str = "text/html", rules: SourceRules | None = None
) -> ExtractedArticle:
    internet = FakeInternet()
    internet.add_site("www.news.example")
    internet.add_page(LINK, Reply(body=body, headers={"Content-Type": content_type}))
    crawler = internet.crawler()
    page = await crawler.fetch_article(ArticleLink(LINK))
    return crawler.extract(page, rules or SourceRules())


async def extract(
    *parts: str, title: str = "<title>Any title</title>", rules: SourceRules | None = None
) -> ExtractedArticle:
    return await extract_bytes("".join([title, *parts]).encode(), "text/html; charset=utf-8", rules)


def json_ld(data: object) -> str:
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def news_article(**properties: object) -> str:
    return json_ld({"@context": "https://schema.org", "@type": "NewsArticle", **properties})


def meta(name: str, content: str) -> str:
    return f'<meta property="{name}" content="{content}">'
