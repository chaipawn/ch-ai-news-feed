import httpx
from bs4 import BeautifulSoup

from news_feed.crawler.plain_text import clean


def absolute_url(base: str, value: str) -> str | None:
    if not value:
        return None
    try:
        url = httpx.URL(base).join(value).copy_with(fragment=None)
        return str(url) if is_web_link(str(url)) and url.host else None
    except httpx.InvalidURL, ValueError:
        return None


def base_address(document: BeautifulSoup, page_url: str) -> str:
    base = document.select_one("base[href]")
    return (absolute_url(page_url, clean(str(base["href"]))) if base else None) or page_url


def is_web_link(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))
