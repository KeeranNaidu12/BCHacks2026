"""Serves the built React app (frontend/dist). Every non-API address returns
index.html, and React Router shows the right page in the browser."""
from pathlib import Path

from flask import Blueprint, abort, current_app, send_from_directory

bp = Blueprint("spa", __name__)

DEFAULT_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

NOT_BUILT = (
    "The React frontend hasn't been built yet. Run `npm install && npm run build` in frontend/, "
    "or use the dev server (`npm run dev`) on http://127.0.0.1:5173."
)


@bp.get("/", defaults={"path": ""})
@bp.get("/<path:path>")
def index(path: str):
    if path == "api" or path.startswith("api/"):
        abort(404)
    dist = Path(current_app.config.get("FRONTEND_DIST", DEFAULT_DIST))
    if path and (dist / path).is_file():
        return send_from_directory(dist, path)
    if not (dist / "index.html").is_file():
        return NOT_BUILT, 503, {"Content-Type": "text/plain; charset=utf-8"}
    return send_from_directory(dist, "index.html")
