"""Load one historical or synthetic boundary into the isolated local demo only.

Use a WGS84 GeoJSON polygon. Never use a fire perimeter as an evacuation order.
The imported boundary is a training overlay, not a current official order.
"""
import argparse
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def apply_boundary(obj):
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (os.environ.get("ROLLCALL_LOCAL_DEMO") != "1"
            or os.environ.get("SMS_PROVIDER") != "mock"
            or url.hostname != "db" or url.path != "/rollcall_demo"):
        raise RuntimeError("Refusing to write outside the isolated mock demo database.")
    from sqlalchemy import select
    from app import create_app
    from app.extensions import db
    from app.geo import store_replay_boundary
    from app.models import Group, Event, CheckIn
    from app.checkins.service import active_event

    app = create_app()
    with app.app_context():
        if app.config["SMS_PROVIDER"] != "mock":
            raise RuntimeError("Mock SMS is required.")
        group = db.session.scalar(select(Group).where(Group.join_keyword == "DEMO-OKANAGAN"))
        if (group is None or group.captain.email != "captain@example.com"
                or not group.name.startswith("Demo —") or not group.households
                or any(not h.address.startswith("Demo household ") or
                       any(not c.opted_out for c in h.contacts) for h in group.households)):
            raise RuntimeError("Expected the existing synthetic group from scripts/seed_demo.py.")
        event = active_event(group.id)
        if event is None:
            event = Event(group_id=group.id, source="replay", started_by=group.captain_id)
            db.session.add(event)
            db.session.flush()
            for household in group.households:
                db.session.add(CheckIn(event_id=event.id, household_id=household.id, status="NO_REPLY"))
        event_id = event.id
        store_replay_boundary(db.session, event_id, obj)
        db.session.commit()
        print(f"Training boundary saved for event {event_id}; no SMS queued by this script.")
        print(f"Dashboard: http://localhost:5174/groups/{group.id}/dashboard")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("geojson", type=Path, help="Single GeoJSON Polygon, MultiPolygon or Feature in EPSG:4326")
    p.add_argument("--apply", action="store_true", help="Write into the isolated mock demo")
    args = p.parse_args()
    obj = json.loads(args.geojson.read_text(encoding="utf-8-sig"))
    # Keep the dry-run free of Flask dependencies.
    import runpy
    normalize = runpy.run_path(str(ROOT / "app" / "geo.py"))["normalize_polygon"]
    obj = normalize(obj)
    if args.apply:
        apply_boundary(obj)
    else:
        print("GeoJSON structure accepted; no database write. PostGIS checks topology on --apply.")


if __name__ == "__main__":
    main()
