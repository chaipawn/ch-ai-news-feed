import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

MIGRATIONS = Path(__file__).parent / "migrations"


class Database:
    def __init__(self, path: Path, migrations: Path = MIGRATIONS) -> None:
        self._path = path
        for migration in sorted(migrations.glob("*.sql"), key=_number_of):
            self._apply(migration)

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._path, autocommit=True)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.autocommit = False
            with connection:
                yield connection

    def _apply(self, migration: Path) -> None:
        number = _number_of(migration)
        with self.transaction() as connection:
            (last_applied,) = connection.execute("PRAGMA user_version").fetchone()
            if number > last_applied:
                connection.executescript(migration.read_text(encoding="utf-8"))
                connection.execute(f"PRAGMA user_version = {number}")


def _number_of(migration: Path) -> int:
    return int(migration.name.partition("_")[0])
