"""The background worker. Run it next to Flask:  python -m app.worker

Each tick: send every queued text, then check for reminders and captain alerts.
About once an hour it also deletes expired emergency data (app/retention.py).
Safe to run more than one copy (rows are claimed with SKIP LOCKED).
"""
import logging
import time

from app import create_app
from app.extensions import db
from app.jobs import run_escalation, send_pending
from app.retention import PURGE_EVERY_SECONDS, purge_expired

log = logging.getLogger("rollcall.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    # The Twilio library logs every request's headers at INFO; keep only its warnings.
    logging.getLogger("twilio.http_client").setLevel(logging.WARNING)
    app = create_app()
    poll = app.config["WORKER_POLL_SECONDS"]
    with app.app_context():
        log.info("Worker started: provider=%s, polling every %ss", app.config["SMS_PROVIDER"], poll)
        next_purge = 0.0  # purge once at start-up, then hourly
        while True:
            try:
                counts = send_pending()
                if any(counts.values()):
                    log.info("Texts: %d sent, %d failed, %d skipped",
                             counts["sent"], counts["failed"], counts["skipped"])
                run_escalation()
                if time.monotonic() >= next_purge:
                    next_purge = time.monotonic() + PURGE_EVERY_SECONDS
                    purged = purge_expired()
                    if purged:
                        log.info("Deleted %d expired check-in(s) and their messages", purged)
            except Exception:
                log.exception("Worker tick failed; retrying")
                db.session.rollback()
            time.sleep(poll)


if __name__ == "__main__":
    main()
