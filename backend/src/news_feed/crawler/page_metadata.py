import json
from collections.abc import Iterator, Mapping

from bs4 import BeautifulSoup

ARTICLE_TYPE_ENDINGS = ("Article", "BlogPosting")


def read_json_ld(document: BeautifulSoup) -> list[object]:
    blocks = []
    for script in document.select('script[type^="application/ld+json" i]'):
        try:
            blocks.append(json.loads(script.get_text(), strict=False))
        except ValueError, RecursionError:
            continue
    return blocks


def find_article(blocks: list[object]) -> Mapping[str, object]:
    return next((node for node in _json_ld_nodes(blocks) if _is_article(node)), {})


def read_meta_tags(document: BeautifulSoup) -> dict[str, list[str]]:
    tags: dict[str, list[str]] = {}
    for tag in document.select("meta[content]"):
        name = tag.get("property") or tag.get("name")
        if name:
            tags.setdefault(str(name).strip().lower(), []).append(str(tag["content"]))
    return tags


def _json_ld_nodes(blocks: list[object]) -> Iterator[dict[str, object]]:
    remaining = blocks[::-1]
    while remaining:
        item = remaining.pop()
        if isinstance(item, list):
            remaining.extend(reversed(item))
        elif isinstance(item, dict):
            yield item
            remaining.append(item.get("@graph"))


def _is_article(node: Mapping[str, object]) -> bool:
    types = node.get("@type")
    return any(
        isinstance(name, str) and name.endswith(ARTICLE_TYPE_ENDINGS)
        for name in (types if isinstance(types, list) else [types])
    )
