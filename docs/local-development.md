# Local development

[Documentation index](README.md) · [Project README](../README.md)

## Prerequisites

- Python 3.12
- Docker with the Compose plugin
- A local PostgreSQL port of `5432` available for Compose

The [Compose file](../docker-compose.yml) starts **only PostGIS** in this checkout. Run Flask on the host. The Redis, worker, and SMS services are not set up here yet.

## Start the database and the Flask app

Run these commands from the repository root in PowerShell.

1. If `.env` is missing, copy the example. Set a local secret key and database password, and make sure the credentials in `DATABASE_URL` match the database settings.

   ```powershell
   Copy-Item .env.example .env
   ```

   Keep `.env` local. Use [`.env.example`](../.env.example) for the variable names, not for production credentials.
2. Create a Python environment and start the database.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   docker compose up -d db
   ```

3. Export the Flask settings in the same shell. Replace the two placeholders with the values from your `.env`. Compose reads `.env` for the database container, but the Flask app reads its settings from the host process environment.

   ```powershell
   $env:SECRET_KEY = "your local secret key"
   $env:DATABASE_URL = "your DATABASE_URL from .env"
   .\.venv\Scripts\python.exe scripts/init_db.py
   .\.venv\Scripts\python.exe -m flask --app wsgi run --host 127.0.0.1 --port 5000
   ```

   On macOS or Linux, use `.venv/bin/python` instead and export `SECRET_KEY` and `DATABASE_URL` in your shell.

4. Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The page is the app's landing page, not a live check-in dashboard.

If the database connection fails on the first run, check `docker compose logs db` and retry the initialization once the database is ready. The `--reset` option drops tables; don't use it against a shared database.

## Run the React frontend

The captain website is a React + TypeScript app in `frontend/`. It needs Node.js 20 or newer.

**While developing** (live reload), run Flask and the React dev server side by side:

```bash
# terminal 1: Flask API on :5000
set -a; source .env; set +a
flask --app wsgi run --debug

# terminal 2: React on :5173 (forwards /api calls to Flask)
cd frontend
npm install        # first time only
npm run dev
```

Open http://127.0.0.1:5173.

**To serve everything from Flask** (like the deployed site), build once and open http://127.0.0.1:5000:

```bash
cd frontend && npm run build
```

`npm run build` also type-checks the code. The build output (`frontend/dist/`) is not committed.

## Run the tests

The tests use a separate database, so they never touch your local data. Create it once, after `docker compose up -d`:

```bash
docker compose exec db createdb -U rollcall rollcall_test
```

Set `TEST_DATABASE_URL` in `.env` (see `.env.example`), then run:

```bash
set -a; source .env; set +a
python -m unittest discover tests
```

Without `TEST_DATABASE_URL`, the database tests are skipped rather than failed.

## Run the simulation separately

The simulation doesn't need the database, Flask, or Twilio. See the [wildfire simulation guide](wildfire-simulation.md) for its requirements and commands.
