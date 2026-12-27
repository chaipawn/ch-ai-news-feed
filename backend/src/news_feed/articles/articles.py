from news_feed.articles.models import SourceRef
from news_feed.database import Database


class Articles:
    def __init__(self, database: Database) -> None:
        self._database = database

    def put_source(self, source: SourceRef) -> None:
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO article_sources (id, name) VALUES (?, ?)"
                " ON CONFLICT (id) DO UPDATE SET name = excluded.name",
                (source.id, source.name),
            )

    def list_sources(self) -> list[SourceRef]:
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT id, name FROM article_sources ORDER BY name COLLATE NOCASE, id"
            )
            return [SourceRef(id, name) for id, name in rows]
