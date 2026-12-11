import os
import shlex
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel

from shorturl_app.schemas import ShortLink
from todo_app.schemas import Item

SERVICES = ("todo_app", "shorturl_app")
URL = "https://example.com/verify?source=smoke"


class OpenAPIPaths(BaseModel):
    paths: dict[str, object]


def request(
    port: int,
    method: str,
    path: str,
    status: int,
    payload: dict[str, str | bool] | None = None,
) -> httpx.Response:
    response = httpx.request(
        method,
        f"http://127.0.0.1:{port}{path}",
        json=payload,
        timeout=3,
        trust_env=False,
    )
    assert response.status_code == status, (
        method,
        path,
        response.status_code,
        response.text,
    )
    return response


def wait_for_docs(port: int) -> None:
    deadline = time.monotonic() + 40
    while True:
        try:
            page = request(port, "GET", "/docs", 200)
            assert "Swagger UI" in page.text
            return
        except httpx.TransportError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.25)


def verify_records(ports: list[int], item: Item, short_id: str) -> None:
    todo_port, shorturl_port = ports
    expected = {
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "completed": item.completed,
    }
    assert request(todo_port, "GET", "/items", 200).json() == [expected]
    assert request(todo_port, "GET", f"/items/{item.id}", 200).json() == expected
    stats = request(shorturl_port, "GET", f"/stats/{short_id}", 200)
    assert stats.json() == {"short_id": short_id, "full_url": URL}
    redirect = request(shorturl_port, "GET", f"/{short_id}", 307)
    assert redirect.headers["location"] == URL


def seed(ports: list[int]) -> tuple[Item, str]:
    todo_port, shorturl_port = ports
    for port in ports:
        wait_for_docs(port)
    todo_openapi = request(todo_port, "GET", "/openapi.json", 200)
    shorturl_openapi = request(shorturl_port, "GET", "/openapi.json", 200)
    assert set(OpenAPIPaths.model_validate_json(todo_openapi.content).paths) == {
        "/items",
        "/items/{item_id}",
    }
    assert set(OpenAPIPaths.model_validate_json(shorturl_openapi.content).paths) == {
        "/shorten",
        "/stats/{short_id}",
        "/{short_id}",
    }

    created = request(todo_port, "POST", "/items", 201, {"title": "Check persistence"})
    item_path = f"/items/{Item.model_validate_json(created.content).id}"
    updated = request(
        todo_port, "PUT", item_path, 200, {"title": "Keep this task", "completed": True}
    )
    item = Item.model_validate_json(updated.content)
    assert item.title == "Keep this task" and item.completed

    disposable = request(todo_port, "POST", "/items", 201, {"title": "Delete this"})
    disposable_path = f"/items/{Item.model_validate_json(disposable.content).id}"
    _ = request(todo_port, "DELETE", disposable_path, 204)
    _ = request(todo_port, "GET", disposable_path, 404)
    _ = request(todo_port, "POST", "/items", 422, {"title": " "})
    _ = request(shorturl_port, "POST", "/shorten", 422, {"url": "invalid"})
    _ = request(shorturl_port, "GET", "/stats/noLink", 404)

    shortened = request(shorturl_port, "POST", "/shorten", 201, {"url": URL})
    link = ShortLink.model_validate_json(shortened.content)
    assert link.short_url == f"http://127.0.0.1:{shorturl_port}/{link.short_id}"

    verify_records(ports, item, link.short_id)
    print(
        "Both services passed the Swagger UI, OpenAPI and HTTP endpoint checks.",
        flush=True,
    )
    return item, link.short_id


def docker(*args: str, capture: bool = False) -> subprocess.CompletedProcess[str]:
    command = ("docker", *args)
    print(shlex.join(command), flush=True)
    return subprocess.run(command, check=True, text=True, capture_output=capture)


def published_port(name: str) -> int:
    mapping = docker("port", name, "80/tcp", capture=True).stdout.strip()
    port = int(mapping.rsplit(":", 1)[1])
    print(f"{name} is listening on 127.0.0.1:{port}", flush=True)
    return port


def check_docker() -> None:
    _ = docker("info", "--format", "{{.ServerVersion}}")
    suffix = uuid.uuid4().hex[:12]
    names = [f"fastapi-homework-check-{name}-{suffix}" for name in ("todo", "shorturl")]
    tags = [f"{name}:local" for name in names]
    with ExitStack() as cleanup:
        for service, name, tag in zip(SERVICES, names, tags, strict=True):
            _ = docker("build", "-t", tag, service)
            _ = cleanup.callback(docker, "image", "rm", tag)
            _ = docker("volume", "create", name)
            _ = cleanup.callback(docker, "volume", "rm", name)

        def start_containers(containers: ExitStack) -> list[int]:
            for name, tag in zip(names, tags, strict=True):
                _ = docker(
                    "run",
                    "-d",
                    "--name",
                    name,
                    "-p",
                    "127.0.0.1::80",
                    "-v",
                    f"{name}:/app/data",
                    tag,
                )
                _ = containers.callback(docker, "rm", "-f", name)
            return [published_port(name) for name in names]

        with ExitStack() as containers:
            ports = start_containers(containers)
            item, short_id = seed(ports)
            _ = docker("restart", *names)
            ports = [published_port(name) for name in names]
            for port in ports:
                wait_for_docs(port)
            verify_records(ports, item, short_id)
            print("Both named volumes retained data after restart.", flush=True)

            _ = docker("stop", *names)
            _ = docker("rm", *names)
            _ = containers.pop_all()

        with ExitStack() as containers:
            ports = start_containers(containers)
            for port in ports:
                wait_for_docs(port)
            verify_records(ports, item, short_id)
            print(
                "Both named volumes retained data after container recreation.",
                flush=True,
            )


def available_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        address = cast(tuple[str, int], sock.getsockname())
        return address[1]


def stop_process(process: subprocess.Popen[bytes]) -> None:
    process.terminate()
    _ = process.wait(timeout=10)


def start_local(directory: str, processes: ExitStack) -> list[int]:
    ports: list[int] = []
    for service, env_var in zip(
        SERVICES, ("TODO_DB_PATH", "SHORTURL_DB_PATH"), strict=True
    ):
        port = available_port()
        env = os.environ | {env_var: str(Path(directory) / f"{service}.sqlite3")}
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                f"{service}.main:app",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            env=env,
        )
        _ = processes.callback(stop_process, process)
        wait_for_docs(port)
        ports.append(port)
    return ports


def check_local() -> None:
    with tempfile.TemporaryDirectory() as directory:
        with ExitStack() as processes:
            item, short_id = seed(start_local(directory, processes))
        with ExitStack() as processes:
            verify_records(start_local(directory, processes), item, short_id)
            print("Both SQLite files retained data after Uvicorn restart.", flush=True)


def main() -> None:
    match sys.argv[1:]:
        case ["local"]:
            check_local()
        case ["docker"]:
            check_docker()
        case _:
            raise SystemExit("Usage: python -m scripts.smoke_test {local,docker}")


if __name__ == "__main__":
    main()
