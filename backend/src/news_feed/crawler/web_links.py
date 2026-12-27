import httpx


def absolute_url(base: str, value: str) -> str | None:
    if not value:
        return None
    try:
        url = httpx.URL(base).join(value)
        return str(url) if is_web_link(str(url)) and url.host else None
    except httpx.InvalidURL, ValueError:
        return None


def is_web_link(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))
