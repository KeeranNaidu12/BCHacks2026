# Local development

[Documentation index](README.md) · [Project README](../README.md)

Everything runs in Docker, so the only thing you need installed is **Docker Desktop** (or Docker with the Compose plugin). You don't need Python, Node.js or PostgreSQL on your machine.

Run every command from the repository root. They work the same in Windows cmd, PowerShell, macOS and Linux unless noted.

## 1. Create `.env`

Copy the example:

```
copy .env.example .env        # Windows
cp .env.example .env          # macOS / Linux
```

Then fill in three values. `SECRET_KEY` can be any long random string. The two phone keys protect stored phone numbers: generate them once and don't change them afterwards, or stored numbers can't be read.

```
python -c "import secrets; print(secrets.token_hex(32))"
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

The first prints a `PHONE_HASH_KEY`, the second a `PHONE_ENC_KEY` (a Fernet key). Both use only the Python standard library.

Leave `SMS_PROVIDER=mock` and `AI_PROVIDER=none` for now: texts are printed in the worker's log instead of sent, and no AI key is needed. Keep `.env` out of git; it's already in `.gitignore`.

## 2. Start everything

```
docker compose up -d --build
```

This starts five containers:

| Service | What it does | Address |
| --- | --- | --- |
| `db` | PostgreSQL 16 with PostGIS | `localhost:5432` |
| `redis` | Rate-limit counters | `localhost:6379` |
| `backend` | Flask API and the Twilio webhook; creates the tables on start | http://localhost:5000 |
| `worker` | Sends queued texts, reminders and captain alerts, runs the AI reader | (no port) |
| `frontend` | React dev server with live reload; forwards `/api` to the backend | http://localhost:5173 |

Open **http://localhost:5173**, sign up as a captain, create a group and add households. Source folders are mounted into the containers, so code changes reload without a rebuild.

Useful commands:

```
docker compose logs -f worker        # see the texts the mock provider "sends"
docker compose logs -f backend       # API requests and errors
docker compose down                  # stop everything (data is kept)
docker compose exec backend python scripts/init_db.py --reset    # drop and recreate all tables
```

`--reset` deletes all data. There's no migration tool, so use it after changing `app/models.py`.

To try a check-in end to end without Twilio, see [SMS check-ins](sms-setup.md#1-try-it-with-the-mock-provider-no-twilio). For a ready-made map with sample households, see the [isolated demo](captain-map.md#isolated-demo).

## 3. Run the tests

The backend tests use their own database, so they never touch your data. Create it once:

```
docker compose exec db createdb -U rollcall rollcall_test
```

Use your `POSTGRES_USER` from `.env` if you changed it. "Already exists" is fine.

Then:

```
docker compose exec backend python -m unittest discover tests
docker compose exec backend python -m unittest discover -s simulation
docker compose exec frontend npm run typecheck
docker compose exec frontend npm test
```

The backend container already has `TEST_DATABASE_URL` set. If you run the tests outside Docker without it, the database tests are skipped rather than failed, so a "passing" run proves little.

## 4. Score the AI reader

`eval/cases.csv` holds labelled replies. The eval runs each one through the same steps as the app (keywords, then the AI, then the safety rules) and compares the status and flags FireWatch would store with the expected answer:

```
docker compose exec backend python eval/run_eval.py
```

It needs `AI_PROVIDER=groq` and `GROQ_API_KEY` in `.env`, and makes one real Groq call per reply that isn't a bare keyword. After editing `.env`, run `docker compose up -d` so the containers pick up the new values; `docker compose restart` doesn't reload `.env`.

## 5. Run the simulation separately

The simulation doesn't need the database, Flask or Twilio. See the [wildfire simulation guide](wildfire-simulation.md).

## Production build

`Dockerfile.render` builds the React app and serves it from Flask with gunicorn, with the worker running in the same container. `render.yaml` deploys it to Render with Postgres and Key Value. The comments in both files explain each setting.
