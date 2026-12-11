FROM python:3.12-slim

WORKDIR /app
ENV SHORTURL_DB_PATH=/app/data/shorturl.sqlite3

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY __init__.py main.py database.py schemas.py ./shorturl_app/

VOLUME ["/app/data"]
EXPOSE 80
CMD ["uvicorn", "shorturl_app.main:app", "--host", "0.0.0.0", "--port", "80"]
