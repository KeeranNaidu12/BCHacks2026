# Flask backend (dev). Source is bind-mounted by docker-compose for live reload.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY . .

EXPOSE 5000

# Create tables (safe to re-run), then start Flask with the reloader.
CMD ["sh", "-c", "python scripts/init_db.py && flask --app wsgi run --host 0.0.0.0 --port 5000 --debug"]
