import sqlite3
from contextlib import closing
from pathlib import Path
from typing import cast


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        _ = connection.execute("""
            CREATE TABLE IF NOT EXISTS links (
                short_id TEXT PRIMARY KEY NOT NULL,
                full_url TEXT NOT NULL
            )
            """)


def insert_link(path: Path, short_id: str, full_url: str) -> bool:
    with closing(sqlite3.connect(path)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO links (short_id, full_url) VALUES (?, ?) ON CONFLICT(short_id) DO NOTHING",
            (short_id, full_url),
        )
        return cursor.rowcount == 1


def get_full_url(path: Path, short_id: str) -> str | None:
    with closing(sqlite3.connect(path)) as connection:
        cursor = connection.execute(
            "SELECT full_url FROM links WHERE short_id = ?", (short_id,)
        )
        row = cast(tuple[str] | None, cursor.fetchone())
        return row[0] if row is not None else None
