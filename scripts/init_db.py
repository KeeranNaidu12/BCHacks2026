"""Enable PostGIS and create all tables. Safe to run more than once.

No migration tool: to change the schema in dev, run with --reset (drops all tables first).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402


def main() -> None:
    app = create_app()
    with app.app_context():
        db.session.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        db.session.commit()
        if "--reset" in sys.argv:
            db.drop_all()
            print("Dropped all tables.")
        db.create_all()
        print("Tables ready:", ", ".join(sorted(db.metadata.tables)))


if __name__ == "__main__":
    main()
