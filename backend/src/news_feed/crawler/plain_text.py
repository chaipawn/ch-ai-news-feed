from bs4 import BeautifulSoup, NavigableString, Tag

LINE_BREAKING_TAGS = {"br", "div", "li", "p"}


def clean(text: str) -> str:
    return " ".join(text.encode(errors="replace").decode().split())


def visible_text(tag: Tag) -> str:
    parts = []
    for node in tag.descendants:
        if type(node) is NavigableString:
            parts.append(node)
        elif isinstance(node, Tag) and node.name in LINE_BREAKING_TAGS:
            parts.append(" ")
    return clean("".join(parts))


def without_markup(text: str) -> str:
    has_markup = "<" in text or "&" in text
    return visible_text(BeautifulSoup(text, "lxml")) if has_markup else clean(text)
