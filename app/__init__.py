from flask import Flask

def create_app():
    app = Flask(__name__)
    from app.dashboard.routes import bp
    app.register_blueprint(bp)
    @app.after_request
    def preview_headers(response):
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'; form-action 'none'; frame-ancestors 'none'"
        return response
    return app
