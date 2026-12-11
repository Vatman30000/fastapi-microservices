import re
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import AsyncClient

from shorturl_app import main
from shorturl_app.schemas import ShortLink

from .client import open_client

pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(tmp_path: Path) -> AsyncGenerator[AsyncClient]:
    async with open_client(
        main.create_app(tmp_path / "shorturl.sqlite3")
    ) as test_client:
        yield test_client


async def test_shorten_redirect_and_stats(client: AsyncClient) -> None:
    full_url = "https://example.com/articles?tag=python#intro"
    response = await client.post("/shorten", json={"url": full_url})
    assert response.status_code == 201
    link = ShortLink.model_validate_json(response.content)
    short_id = link.short_id
    assert re.fullmatch(r"[a-zA-Z0-9]{6}", short_id)
    assert link.short_url == f"http://testserver/{short_id}"

    redirect = await client.get(link.short_url, follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"] == full_url

    stats = await client.get(f"/stats/{short_id}")
    assert stats.status_code == 200
    assert stats.json() == {"short_id": short_id, "full_url": full_url}


async def test_same_url_gets_distinct_ids(client: AsyncClient) -> None:
    payload = {"url": "https://example.com/"}
    first = await client.post("/shorten", json=payload)
    second = await client.post("/shorten", json=payload)

    assert first.status_code == second.status_code == 201
    first_link = ShortLink.model_validate_json(first.content)
    second_link = ShortLink.model_validate_json(second.content)
    assert first_link.short_id != second_link.short_id


@pytest.mark.parametrize("path", ["/noLink", "/stats/noLink"])
async def test_missing_link(client: AsyncClient, path: str) -> None:
    assert (await client.get(path, follow_redirects=False)).status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"url": ""},
        {"url": "example.com"},
        {"url": "https://"},
        {"url": "ftp://example.com/"},
        {"url": "https://not a host/"},
        {"url": 42},
    ],
)
async def test_invalid_url(client: AsyncClient, payload: dict[str, object]) -> None:
    assert (await client.post("/shorten", json=payload)).status_code == 422


async def test_collision_retries_without_overwriting(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    short_ids = iter(["same01", "same01", "next02"])
    monkeypatch.setattr(main, "generate_short_id", lambda: next(short_ids))
    first_url = "https://example.com/first"
    second_url = "https://example.com/second"

    first = await client.post("/shorten", json={"url": first_url})
    second = await client.post("/shorten", json={"url": second_url})

    assert first.status_code == second.status_code == 201
    assert ShortLink.model_validate_json(first.content).short_id == "same01"
    assert ShortLink.model_validate_json(second.content).short_id == "next02"
    assert (await client.get("/stats/same01")).json() == {
        "short_id": "same01",
        "full_url": first_url,
    }
    assert (await client.get("/stats/next02")).json() == {
        "short_id": "next02",
        "full_url": second_url,
    }


async def test_link_survives_app_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "shorturl.sqlite3"
    full_url = "https://example.com/"
    async with open_client(main.create_app(db_path)) as client:
        response = await client.post("/shorten", json={"url": full_url})
        assert response.status_code == 201
        short_id = ShortLink.model_validate_json(response.content).short_id

    async with open_client(main.create_app(db_path)) as client:
        assert (await client.get(f"/stats/{short_id}")).json() == {
            "short_id": short_id,
            "full_url": full_url,
        }
        assert (await client.get("/docs")).status_code == 200
