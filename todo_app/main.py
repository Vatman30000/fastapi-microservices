import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Response, status
from fastapi import Path as PathParam

from . import database
from .schemas import Item, ItemInput

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "todo.sqlite3"
ItemId = Annotated[int, PathParam(le=2**63 - 1, ge=-(2**63))]


def create_app(database_path: Path | None = None) -> FastAPI:
    db_path = database_path or Path(os.getenv("TODO_DB_PATH", DEFAULT_DB_PATH))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        database.initialize(db_path)
        yield

    app = FastAPI(title="ToDo Service", lifespan=lifespan)

    @app.post("/items", status_code=status.HTTP_201_CREATED)
    def create_item(item: ItemInput) -> Item:
        return database.create_item(db_path, item)

    @app.get("/items")
    def list_items() -> list[Item]:
        return database.list_items(db_path)

    @app.get("/items/{item_id}")
    def get_item(item_id: ItemId) -> Item:
        item = database.get_item(db_path, item_id)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
        return item

    @app.put("/items/{item_id}")
    def update_item(item_id: ItemId, item: ItemInput) -> Item:
        updated = database.update_item(db_path, item_id, item)
        if updated is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
        return updated

    @app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_item(item_id: ItemId) -> Response:
        if not database.delete_item(db_path, item_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app


app = create_app()
