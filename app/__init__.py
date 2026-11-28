from flask import Flask

from app.config import Config
from app.extensions import db


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config())

    db.init_app(app)

    from app import models  # noqa: F401  registers tables with SQLAlchemy

    from app.dashboard.routes import bp as dashboard_bp

    app.register_blueprint(dashboard_bp)

    return app
