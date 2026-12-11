FROM python:3.12-slim

WORKDIR /app
ENV TODO_DB_PATH=/app/data/todo.sqlite3

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY __init__.py main.py database.py schemas.py ./todo_app/

VOLUME ["/app/data"]
EXPOSE 80
CMD ["uvicorn", "todo_app.main:app", "--host", "0.0.0.0", "--port", "80"]
