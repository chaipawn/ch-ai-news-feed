import re
from urllib.parse import urlsplit

TRACKING_PARAMETER = re.compile(r"(utm_[^=]*|fbclid|gclid)(=|$)", re.IGNORECASE)


def is_web_link(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def comparable_link(url: str) -> str:
    address, _, query = url.partition("#")[0].partition("?")
    kept = [part for part in query.split("&") if part and not TRACKING_PARAMETER.match(part)]
    return f"{address}?{'&'.join(kept)}" if kept else address
