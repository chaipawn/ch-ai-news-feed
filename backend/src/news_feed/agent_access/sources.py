from collections.abc import Sequence

from news_feed.articles import InvalidQueryError, SourceRef


def ids_of_source(name: str | None, sources: Sequence[SourceRef]) -> tuple[int, ...] | None:
    if name is None:
        return None
    ids = tuple(source.id for source in sources if source.name.casefold() == name.casefold())
    if sources and not ids:
        names = ", ".join(dict.fromkeys(source.name for source in sources))
        raise InvalidQueryError(f"There is no source called {name}. The sources are: {names}.")
    return ids
