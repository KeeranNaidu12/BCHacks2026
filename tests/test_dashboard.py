import unittest
from app import create_app

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()

    def test_pages_render(self):
        for path in ('/', '/preview/login', '/preview/signup', '/preview/join', '/privacy', '/preview/groups', '/preview/groups/create', '/preview/households', '/preview/dashboard', '/preview/dashboard/list'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_preview_never_accepts_form_submission(self):
        self.assertEqual(self.client.post('/preview/login').status_code, 405)

    def test_dashboard_is_not_live(self):
        self.assertIn(b'no live event', self.client.get('/preview/dashboard').data)
