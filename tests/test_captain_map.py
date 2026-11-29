"""Ownership, empty-state and map distance tests. DB tests use the test database."""
from unittest.mock import patch
from app.dashboard.wildfires import distance_km, nearby_fires
from conftest import DatabaseTestCase
import unittest


class FireDistanceTests(unittest.TestCase):
    def test_distance_and_order(self):
        self.assertAlmostEqual(distance_km((49, -119), (49, -119)), 0)
        self.assertAlmostEqual(distance_km((0, 0), (0, 1)), 111.19, places=2)
        fires = [{'id':'far','lat':52,'lng':-119}, {'id':'near','lat':49.1,'lng':-119}]
        self.assertEqual(nearby_fires((49,-119), fires)[0]['id'], 'near')


class CaptainMapTests(DatabaseTestCase):
    def test_owner_only_and_empty_group(self):
        self.signup()
        group = self.create_group()
        path = f"/api/groups/{group['id']}/map"
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.json['households'], [])
        self.assertIsNone(response.json['center'])
        self.assertIsNone(response.json['event'])
        with patch('app.dashboard.routes.fetch_fires') as fetch:
            self.assertEqual(self.client.get(path+'/fires').json['state'], 'no_location')
            fetch.assert_not_called()
        other = self.captain_client('other@example.com','250-555-0124')
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(other.get(path+'/fires').status_code, 404)
        self.logout()
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path+'/fires').status_code, 401)
