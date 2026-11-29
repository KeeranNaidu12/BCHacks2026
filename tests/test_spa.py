"""Flask serves the built React app for page addresses, and JSON for /api."""
import tempfile
import unittest
from pathlib import Path

from app import create_app


class SpaTests(unittest.TestCase):
    def setUp(self):
        self.dist = tempfile.TemporaryDirectory()
        root = Path(self.dist.name)
        (root / "index.html").write_text("<!doctype html><div id=root></div>")
        (root / "assets").mkdir()
        (root / "assets" / "app.js").write_text("console.log('app')")
        self.client = create_app({"FRONTEND_DIST": root, "RATELIMIT_ENABLED": False}).test_client()

    def tearDown(self):
        self.dist.cleanup()

    def get(self, path):
        """GET and close the response, so the served file isn't left open."""
        response = self.client.get(path)
        response.get_data()
        response.close()
        return response

    def test_pages_return_the_react_app(self):
        for path in ("/", "/login", "/signup", "/account", "/groups", "/groups/new", "/groups/3/edit", "/groups/3/households", "/households/4/edit", "/join", "/preview/dashboard", "/no-such-page"):
            with self.subTest(path=path):
                response = self.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b'<div id=root>', response.data)

    def test_built_assets_are_served(self):
        self.assertEqual(self.get("/assets/app.js").data, b"console.log('app')")

    def test_unknown_api_routes_are_json_404(self):
        response = self.client.get("/api/nope")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json(), {"error": "Not found."})

    def test_security_headers(self):
        csp = self.get("/").headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)

    def test_missing_build_explains_what_to_do(self):
        client = create_app({"FRONTEND_DIST": Path(self.dist.name) / "missing"}).test_client()
        response = client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertIn(b"npm run build", response.data)
