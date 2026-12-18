import os
import unittest

from fastapi.testclient import TestClient

from backend.app import app
from tests.database.support import TEST_DATABASE_URL, create_test_pool, reset_test_database


@unittest.skipUnless(
    TEST_DATABASE_URL,
    "Set STOCKROOM_TEST_DATABASE_URL to a dedicated disposable PostgreSQL database",
)
class ApiIntegrationCase(unittest.TestCase):
    def setUp(self):
        self.previous_environment = {
            key: os.environ.get(key)
            for key in ("DATABASE_URL", "STOCKROOM_BOOTSTRAP_TOKEN", "STOCKROOM_COOKIE_SECURE")
        }
        os.environ["DATABASE_URL"] = TEST_DATABASE_URL
        os.environ["STOCKROOM_BOOTSTRAP_TOKEN"] = (
            "test-bootstrap-token-with-at-least-32-characters"
        )
        os.environ["STOCKROOM_COOKIE_SECURE"] = "false"
        pool = create_test_pool()
        try:
            reset_test_database(pool)
        finally:
            pool.close()

        self.client_context = TestClient(app, headers={"Origin": "http://localhost:5173"})
        self.client = self.client_context.__enter__()
        self.addCleanup(self._close_client)
        response = self.client.post(
            "/api/auth/bootstrap",
            headers={"X-Setup-Token": os.environ["STOCKROOM_BOOTSTRAP_TOKEN"]},
            json={
                "username": "owner",
                "password": "correct-horse-battery",
                "event_name": "Test & Event",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("access_token", response.json())
        self.assertEqual(
            response.cookies.get("stockroom_session"),
            self.client.cookies.get("stockroom_session"),
        )
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertIn("samesite=strict", response.headers["set-cookie"].lower())
        self.admin_headers = {}
        event = self.client.post("/api/events", json={"name": "Test & Event"})
        self.assertEqual(event.status_code, 201, event.text)
        self.event_id = event.json()["event_id"]
        self.create_product()
        self.create_location("MAIN", "Main Stock")
        self.create_location("STAND1", "Stand 1")

    def tearDown(self):
        for key, value in self.previous_environment.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _close_client(self):
        self.client_context.__exit__(None, None, None)

    def create_product(self, **overrides):
        product = {
            "sku": "TEE-BLK-L",
            "name": "Tour Tee",
            "variant": "Black / Large",
            "barcode": "123456",
        }
        product.update(overrides)
        return self.client.post(
            f"/api/events/{self.event_id}/products",
            headers=self.admin_headers,
            json=product,
        )

    def create_location(self, location_id, name):
        return self.client.post(
            f"/api/events/{self.event_id}/locations",
            headers=self.admin_headers,
            json={"location_id": location_id, "name": name},
        )

    def set_opening(self, location="MAIN", quantity=30):
        return self.client.put(
            f"/api/events/{self.event_id}/opening-stock",
            headers=self.admin_headers,
            json={"location_id": location, "sku": "TEE-BLK-L", "quantity": quantity},
        )

    def add_user(self, username, role):
        response = self.client.post(
            "/api/users",
            headers=self.admin_headers,
            json={"username": username, "password": "staff-password-2026", "role": role},
        )
        self.assertEqual(response.status_code, 201, response.text)
        login_context = TestClient(app, headers={"Origin": "http://localhost:5173"})
        login_client = login_context.__enter__()
        self.addCleanup(login_context.__exit__, None, None, None)
        login = login_client.post(
            "/api/auth/login",
            json={"username": username, "password": "staff-password-2026"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        return login_client
