from flask import Flask, jsonify, request
from flask_wtf.csrf import CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import Config
from app.extensions import csrf, db, limiter, login_manager
from app import models
from app.auth.routes import bp as auth_bp
from app.checkins.routes import bp as checkins_bp
from app.groups.routes import bp as groups_bp
from app.dashboard.routes import bp as captain_map_bp
from app.households.routes import bp as households_bp
from app.spa import bp as spa_bp
from app.webhooks.routes import bp as webhooks_bp

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data: https://*.tile.openstreetmap.org https://tile.openstreetmap.org",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config())
    if overrides:
        app.config.update(overrides)  # tests: mock SMS, test DB

    if app.config.get("TRUST_PROXY"):

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(checkins_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(households_bp)
    app.register_blueprint(captain_map_bp)
    app.register_blueprint(webhooks_bp)
    app.register_blueprint(spa_bp)  # last: catch-all that serves the React app

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        # The React client sees X-CSRF-Error, fetches a fresh token and retries once.
        return jsonify(error=error.description), 400, {"X-CSRF-Error": "1"}

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found."), 404
        return error

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return resp

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    return app