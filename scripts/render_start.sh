#!/bin/sh
# Starts FireWatch on Render (see Dockerfile.render and render.yaml).
set -e

# Enable PostGIS and create the tables. Safe to run on every deploy.
python scripts/init_db.py

# The worker sends queued texts, reminders and captain alerts, and runs the AI reader.
# It runs next to the web server so one Render service is enough: Render's background
# workers aren't on the free plan.
python -m app.worker &

exec gunicorn wsgi:app \
    --bind "0.0.0.0:${PORT:-10000}" \
    --workers 2 --threads 4 --timeout 30 \
    --access-logfile -
