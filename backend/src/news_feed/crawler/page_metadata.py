import json
import math
import re
from collections.abc import Iterator, Mapping
from itertools import accumulate

from bs4 import BeautifulSoup

ARTICLE_TYPE_ENDINGS = ("Article", "BlogPosting")
ARTICLE_TEXT_NAMES = {"articlebody", "text"}
MAX_RAW_STRING_CHARACTERS = 1000
MAX_RAW_METADATA_BYTES = 64 * 1024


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


def to_raw_metadata(json_ld: list[object], meta: Mapping[str, list[str]]) -> str:
    blocks = [_to_json(block) for block in _blocks_without_article_text(json_ld)]
    tags = [
        f"{_to_json(name)}:{_to_json(contents)}"
        for name, contents in _object_without_article_text(meta).items()
    ]
    room = MAX_RAW_METADATA_BYTES - len(_join_raw_metadata([], []))
    kept = _smallest_that_fit([*blocks, *tags], room)
    return _join_raw_metadata(
        [block for position, block in enumerate(blocks) if position in kept],
        [tag for position, tag in enumerate(tags, start=len(blocks)) if position in kept],
    )


def _join_raw_metadata(blocks: list[str], tags: list[str]) -> str:
    return f'{{"json_ld":[{",".join(blocks)}],"meta":{{{",".join(tags)}}}}}'


def _smallest_that_fit(entries: list[str], room: int) -> set[int]:
    sizes = [len(f"{entry},".encode()) for entry in entries]
    smallest_first = sorted(range(len(entries)), key=sizes.__getitem__)
    totals = accumulate(sizes[position] for position in smallest_first)
    return {
        position for position, total in zip(smallest_first, totals, strict=True) if total <= room
    }


def _blocks_without_article_text(blocks: list[object]) -> Iterator[object]:
    for block in blocks:
        if _is_too_long(block):
            continue
        try:
            yield _without_article_text(block)
        except RecursionError:
            continue


def _without_article_text(value: object) -> object:
    if isinstance(value, dict):
        return _object_without_article_text(value)
    if isinstance(value, list):
        return [_without_article_text(item) for item in value if not _is_too_long(item)]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return _storable(value) if isinstance(value, str) else value


def _object_without_article_text(properties: Mapping[str, object]) -> dict[str, object]:
    return {
        _storable(name): _without_article_text(value)
        for name, value in properties.items()
        if not (_names_article_text(name) or _is_too_long(name) or _is_too_long(value))
    }


def _names_article_text(name: str) -> bool:
    return re.split("[:/#]", name)[-1].lower() in ARTICLE_TEXT_NAMES


def _is_too_long(value: object) -> bool:
    return isinstance(value, str) and len(value) > MAX_RAW_STRING_CHARACTERS


def _storable(text: str) -> str:
    return text.encode(errors="replace").decode()


def _to_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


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
