# ToDo and Short URL services

Two independent FastAPI applications with separate SQLite databases.

## Local development

With Python 3.12 or newer and uv, run these commands from the project root. Start the services in separate terminals.

```bash
uv sync --locked
uv run --locked uvicorn todo_app.main:app --port 8000
uv run --locked uvicorn shorturl_app.main:app --port 8001
```

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked basedpyright --warnings
uv run --locked pytest
```

In DBeaver, create two SQLite connections after the services have started. Select the existing files `todo_app/data/todo.sqlite3` and `shorturl_app/data/shorturl.sqlite3`. Use the SQL editor to inspect the data after making API requests.

```sql
SELECT id, title, description, completed FROM items ORDER BY id;
SELECT short_id, full_url FROM links ORDER BY short_id;
```

Run each query in its corresponding database. SQLite stores completion as `0` or `1`. Set `TODO_DB_PATH` or `SHORTURL_DB_PATH` before starting a service to use a different file.

## Docker

Use the following image and container names for this project. The run commands bind to localhost and use host ports 8000 and 8001. Stop the local Uvicorn processes before using the same ports in Docker.

```bash
docker build -t todo-service:local todo_app/
docker build -t shorturl-service:local shorturl_app/
docker volume create todo_data
docker volume create shorturl_data
docker run -d --name todo-service -p 127.0.0.1:8000:80 -v todo_data:/app/data todo-service:local
docker run -d --name shorturl-service -p 127.0.0.1:8001:80 -v shorturl_data:/app/data shorturl-service:local
```

Use the Swagger steps below to create a task and a short link. Save both IDs and leave the records in place. Restart both containers, then confirm that the same IDs still resolve.

```bash
docker restart todo-service shorturl-service
```

Remove the two stopped containers, rerun both original `docker run` commands, and check the same IDs again. The databases are stored in the named volumes.

```bash
docker stop todo-service shorturl-service
docker rm todo-service shorturl-service
```

Refresh the Docker requirements files after changing runtime dependencies. Both services currently share the same runtime dependencies.

```bash
uv lock
uv export --locked --no-dev --no-hashes --no-emit-project -o todo_app/requirements.txt
uv export --locked --no-dev --no-hashes --no-emit-project -o shorturl_app/requirements.txt
```

## Swagger verification

1. Open [ToDo Swagger UI](http://127.0.0.1:8000/docs). Use **POST /items** with `{"title":"Buy milk"}`. Record the returned ID. Check **GET /items** and **GET /items/{item_id}**.
2. Use **PUT /items/{item_id}** with `{"title":"Buy oat milk","completed":true}`. PUT replaces the task fields. Omitted values default to `null` for `description` and `false` for `completed`. For a CRUD check, delete it with **DELETE /items/{item_id}**, then confirm that fetching it returns `404`. Use a separate task for the persistence check.
3. Open [Short URL Swagger UI](http://127.0.0.1:8001/docs). Use **POST /shorten** with `{"url":"https://example.com/?source=demo"}`. Open the returned `short_url` in your browser and check **GET /stats/{short_id}** for the stored `full_url`. Pydantic normalizes HTTP and HTTPS URLs before storage.
4. To inspect the redirect response directly, run `curl -i 'http://127.0.0.1:8001/SHORT_ID'` with your ID. Expect `307` and a `Location` header. Submit the same URL again and compare the IDs.
5. Try a missing ID such as `noLink` for Short URL and an unused numeric ID for ToDo. Expect `404`. A task with a blank title or a shortening request with `{"url":"example.com"}` returns `422`.

## Integration checks

Run from the project root after syncing the development dependencies.

```bash
uv run --locked python -m scripts.smoke_test local
uv run --locked python -m scripts.smoke_test docker
```

Both modes check the API and Swagger on dynamically allocated localhost ports. Local mode uses temporary SQLite files and restarts the Uvicorn processes. Docker mode builds both images and checks that the records survive a restart and container recreation with the same volumes. It removes its uniquely named containers, images, and volumes when finished.

## Published Docker images

- [ToDo Service](https://hub.docker.com/r/vatman30000/todo-service)
- [Short URL Service](https://hub.docker.com/r/vatman30000/shorturl-service)

```bash
docker pull vatman30000/todo-service:latest
docker pull vatman30000/shorturl-service:latest
```
