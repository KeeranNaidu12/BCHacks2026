import unittest
from app import create_app

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()

    def test_pages_render(self):
        for path in ('/', '/preview/join', '/privacy', '/preview/groups', '/preview/groups/create', '/preview/households', '/preview/dashboard', '/preview/dashboard/list'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_preview_never_accepts_form_submission(self):
        self.assertEqual(self.client.post('/preview/join').status_code, 405)

    def test_dashboard_is_not_live(self):
        self.assertIn(b'no live event', self.client.get('/preview/dashboard').data)

    def test_old_preview_auth_links_redirect_to_real_pages(self):
        for old, new in (('/preview/signup', '/signup'), ('/preview/login', '/login')):
            with self.subTest(path=old):
                response = self.client.get(old)
                self.assertEqual(response.status_code, 301)
                self.assertEqual(response.headers['Location'], new)
