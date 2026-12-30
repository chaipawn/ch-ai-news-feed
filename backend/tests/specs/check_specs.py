"""Check that every spec is valid Gherkin, and count its scenarios."""

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from gherkin.errors import ParserError
from gherkin.parser import Parser

ROOT = Path(__file__).parents[3]


def scenarios_in(children: list[Any]) -> Iterator[Any]:
    for child in children:
        if "rule" in child:
            yield from scenarios_in(child["rule"]["children"])
        elif "scenario" in child:
            yield child["scenario"]


def main() -> int:
    total = 0
    failed = False
    for path in sorted((ROOT / "specs").rglob("*.feature")):
        name = path.relative_to(ROOT)
        try:
            document: Any = Parser().parse(path.read_text(encoding="utf-8"))
        except ParserError as error:
            print(f"{name}: invalid\n{error}")
            failed = True
            continue
        feature = document.get("feature")
        count = len(list(scenarios_in(feature["children"]))) if feature else 0
        print(f"{name}: {count} scenarios")
        failed = failed or count == 0
        total += count
    print(f"Total: {total} scenarios")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
