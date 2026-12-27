import sqlite3
from pathlib import Path

import pytest

from news_feed.database import Database

CREATE_NOTES = "CREATE TABLE notes (text TEXT NOT NULL);"


@pytest.fixture
def migrations(tmp_path: Path) -> Path:
    folder = tmp_path / "migrations"
    folder.mkdir()
    return folder


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "test.db"


def add_note(text: str) -> str:
    return f"INSERT INTO notes VALUES ('{text}');"


def notes_in(database: Database) -> list[str]:
    with database.transaction() as connection:
        return [text for (text,) in connection.execute("SELECT text FROM notes ORDER BY rowid")]


def test_runs_migrations_in_number_order(path: Path, migrations: Path) -> None:
    (migrations / "10_tenth.sql").write_text(add_note("tenth"))
    (migrations / "2_second.sql").write_text(add_note("second"))
    (migrations / "1_first.sql").write_text(CREATE_NOTES)

    assert notes_in(Database(path, migrations)) == ["second", "tenth"]


def test_runs_each_migration_once(path: Path, migrations: Path) -> None:
    (migrations / "0001_notes.sql").write_text(CREATE_NOTES + add_note("first"))
    Database(path, migrations)

    assert notes_in(Database(path, migrations)) == ["first"]


def test_runs_only_new_migrations_on_an_existing_database(path: Path, migrations: Path) -> None:
    (migrations / "0001_notes.sql").write_text(CREATE_NOTES + add_note("first"))
    Database(path, migrations)
    (migrations / "0002_more.sql").write_text(add_note("second"))

    assert notes_in(Database(path, migrations)) == ["first", "second"]


def test_refuses_to_open_when_a_migration_fails(path: Path, migrations: Path) -> None:
    (migrations / "0001_broken.sql").write_text("CREATE TABLE notes (;")

    with pytest.raises(sqlite3.OperationalError):
        Database(path, migrations)


def test_keeps_nothing_from_a_failed_migration(path: Path, migrations: Path) -> None:
    (migrations / "0001_notes.sql").write_text(CREATE_NOTES + add_note("first"))
    broken = migrations / "0002_more.sql"
    broken.write_text(
        "CREATE TABLE extra (id INTEGER);" + add_note("second") + "INSERT INTO missing VALUES (1);"
    )
    with pytest.raises(sqlite3.OperationalError):
        Database(path, migrations)

    broken.write_text("CREATE TABLE extra (id INTEGER);" + add_note("fixed"))

    assert notes_in(Database(path, migrations)) == ["first", "fixed"]


def test_keeps_nothing_from_a_failed_transaction(path: Path, migrations: Path) -> None:
    (migrations / "0001_notes.sql").write_text(CREATE_NOTES)
    database = Database(path, migrations)

    with pytest.raises(sqlite3.OperationalError), database.transaction() as connection:
        connection.execute(add_note("lost"))
        connection.execute("INSERT INTO missing VALUES (1)")

    assert notes_in(database) == []
