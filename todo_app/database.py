import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import cast

from .schemas import Item, ItemInput

type ItemRow = tuple[int, str, str | None, int]


@contextmanager
def connect(path: Path) -> Generator[sqlite3.Connection]:
    with closing(sqlite3.connect(path)) as connection, connection:
        yield connection


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        _ = connection.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1))
            )
            """)


def item_from_row(row: ItemRow) -> Item:
    item_id, title, description, completed = row
    return Item(
        id=item_id, title=title, description=description, completed=bool(completed)
    )


def create_item(path: Path, item: ItemInput) -> Item:
    with connect(path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO items (title, description, completed)
            VALUES (?, ?, ?)
            RETURNING id, title, description, completed
            """,
            (item.title, item.description, item.completed),
        )
        row = cast(ItemRow | None, cursor.fetchone())
        if row is None:
            raise RuntimeError("SQLite did not return the inserted item")
        return item_from_row(row)


def list_items(path: Path) -> list[Item]:
    with connect(path) as connection:
        rows: list[ItemRow] = connection.execute(
            "SELECT id, title, description, completed FROM items ORDER BY id"
        ).fetchall()
        return [item_from_row(row) for row in rows]


def get_item(path: Path, item_id: int) -> Item | None:
    with connect(path) as connection:
        cursor = connection.execute(
            "SELECT id, title, description, completed FROM items WHERE id = ?",
            (item_id,),
        )
        row = cast(ItemRow | None, cursor.fetchone())
        return item_from_row(row) if row is not None else None


def update_item(path: Path, item_id: int, item: ItemInput) -> Item | None:
    with connect(path) as connection:
        cursor = connection.execute(
            """
            UPDATE items SET title = ?, description = ?, completed = ?
            WHERE id = ?
            RETURNING id, title, description, completed
            """,
            (item.title, item.description, item.completed, item_id),
        )
        row = cast(ItemRow | None, cursor.fetchone())
        return item_from_row(row) if row is not None else None


def delete_item(path: Path, item_id: int) -> bool:
    with connect(path) as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
        return cursor.rowcount == 1
