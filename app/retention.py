"""Delete emergency data once its retention period is over.

When a captain sends All clear, app/checkins/service.py sets the event's purge_after to
now + RETENTION_HOURS (72 by default). After that time, purge_expired() deletes the event.
The database then removes everything that belongs to it (check-ins, replies, text messages,
flags) through ON DELETE CASCADE. Setup data (captains, groups, households, phone numbers)
is never touched.

The worker (app/worker.py) runs this about once an hour. To run it once by hand:
    python -m app.retention
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import delete

from app.extensions import db
from app.models import Event

log = logging.getLogger(__name__)

PURGE_EVERY_SECONDS = 60 * 60


def purge_expired(now: datetime | None = None) -> int:
    """Delete every ended event whose purge time has passed. Returns how many were deleted."""
    now = now or datetime.now(timezone.utc)
    result = db.session.execute(
        delete(Event).where(
            Event.ended_at.is_not(None),  # never a check-in that's still running
            Event.purge_after.is_not(None),
            Event.purge_after <= now,
        )
    )
    db.session.commit()
    return result.rowcount


def main() -> None:
    from app import create_app  # noqa: PLC0415 (only needed when run as a script)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    with create_app().app_context():
        log.info("Deleted %d expired check-in(s) and their messages", purge_expired())


if __name__ == "__main__":
    main()
