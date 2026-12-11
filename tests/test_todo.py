from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import AsyncClient

from todo_app.main import create_app
from todo_app.schemas import Item

from .client import open_client

pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(tmp_path: Path) -> AsyncGenerator[AsyncClient]:
    async with open_client(create_app(tmp_path / "todo.sqlite3")) as test_client:
        yield test_client


async def test_item_lifecycle(client: AsyncClient) -> None:
    assert (await client.get("/items")).json() == []

    created = await client.post("/items", json={"title": "Buy milk"})
    assert created.status_code == 201
    item = Item.model_validate_json(created.content)
    expected = {
        "id": item.id,
        "title": "Buy milk",
        "description": None,
        "completed": False,
    }
    assert created.json() == expected
    item_path = f"/items/{item.id}"
    assert (await client.get(item_path)).json() == expected
    assert (await client.get("/items")).json() == [expected]

    changes = {"title": "Buy oat milk", "description": "Two cartons", "completed": True}
    updated = await client.put(item_path, json=changes)
    assert updated.status_code == 200
    assert updated.json() == {"id": item.id, **changes}
    assert (await client.get(item_path)).json() == updated.json()

    deleted = await client.delete(item_path)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert (await client.get(item_path)).status_code == 404
    assert (await client.get("/items")).json() == []


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
async def test_missing_item(client: AsyncClient, method: str) -> None:
    payload = {"title": "Missing"} if method == "PUT" else None
    response = await client.request(method, "/items/999", json=payload)
    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": "   "},
        {"title": 42},
        {"title": "Read", "description": 42},
        {"title": "Read", "completed": "true"},
    ],
)
async def test_invalid_item(client: AsyncClient, payload: dict[str, object]) -> None:
    assert (await client.post("/items", json=payload)).status_code == 422
    assert (await client.get("/items")).json() == []


async def test_invalid_update_keeps_existing_item(client: AsyncClient) -> None:
    created = await client.post("/items", json={"title": "Read"})
    assert created.status_code == 201
    item = Item.model_validate_json(created.content)
    item_path = f"/items/{item.id}"
    assert (await client.put(item_path, json={"completed": True})).status_code == 422
    assert (await client.get(item_path)).json() == created.json()


@pytest.mark.parametrize("item_id", ["invalid", "9223372036854775808"])
async def test_invalid_item_id(client: AsyncClient, item_id: str) -> None:
    assert (await client.get(f"/items/{item_id}")).status_code == 422


async def test_item_survives_app_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "todo.sqlite3"
    async with open_client(create_app(db_path)) as client:
        response = await client.post(
            "/items", json={"title": "Keep me", "completed": True}
        )
        assert response.status_code == 201

    async with open_client(create_app(db_path)) as client:
        assert (await client.get("/items")).json() == [response.json()]
        assert (await client.get("/docs")).status_code == 200
