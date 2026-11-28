from flask import Flask


def create_app() -> Flask:
    app = Flask(__name__)

    from app.dashboard.routes import bp as dashboard_bp

    app.register_blueprint(dashboard_bp)

    return app
