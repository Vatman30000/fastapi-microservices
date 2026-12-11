import os
import secrets
import string
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from . import database
from .schemas import LinkStats, ShortenRequest, ShortLink

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "shorturl.sqlite3"
BASE62 = string.ascii_letters + string.digits


def generate_short_id() -> str:
    return "".join(secrets.choice(BASE62) for _ in range(6))


def create_app(database_path: Path | None = None) -> FastAPI:
    db_path = database_path or Path(os.getenv("SHORTURL_DB_PATH", DEFAULT_DB_PATH))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        database.initialize(db_path)
        yield

    app = FastAPI(title="Short URL Service", lifespan=lifespan)

    def find_full_url(short_id: str) -> str:
        full_url = database.get_full_url(db_path, short_id)
        if full_url is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
        return full_url

    @app.post("/shorten", status_code=status.HTTP_201_CREATED)
    def shorten(link: ShortenRequest, request: Request) -> ShortLink:
        full_url = str(link.url)
        while True:
            short_id = generate_short_id()
            if database.insert_link(db_path, short_id, full_url):
                break

        short_url = request.url_for("redirect_to_url", short_id=short_id)
        return ShortLink(short_id=short_id, short_url=str(short_url))

    @app.get("/stats/{short_id}")
    def get_stats(short_id: str) -> LinkStats:
        return LinkStats(short_id=short_id, full_url=find_full_url(short_id))

    @app.get("/{short_id}", response_class=RedirectResponse)
    def redirect_to_url(short_id: str) -> RedirectResponse:
        return RedirectResponse(
            find_full_url(short_id), status_code=status.HTTP_307_TEMPORARY_REDIRECT
        )

    return app


app = create_app()
