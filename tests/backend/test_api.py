import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi import Response
from fastapi.testclient import TestClient
from psycopg import OperationalError

from backend.auth import set_session_cookie
from tests.backend.support import ApiIntegrationCase


class ApiIntegrationTests(ApiIntegrationCase):
    def test_health_endpoint_checks_database_readiness(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"status": "ok"})

        with patch("backend.app.get_pool", side_effect=OperationalError("database down")):
            unavailable = self.client.get("/api/health")
        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(unavailable.json(), {"detail": "Database unavailable"})

    def test_bootstrap_token_is_required_and_cannot_be_reused_to_create_an_admin(self):
        configured_token = os.environ.pop("STOCKROOM_BOOTSTRAP_TOKEN")
        try:
            unconfigured = self.client.post(
                "/api/auth/bootstrap",
                json={"username": "attacker", "password": "correct-horse-battery", "event_name": "Fake"},
            )
        finally:
            os.environ["STOCKROOM_BOOTSTRAP_TOKEN"] = configured_token
        self.assertEqual(unconfigured.status_code, 503)
        no_secret = self.client.post(
            "/api/auth/bootstrap",
            json={"username": "attacker", "password": "correct-horse-battery", "event_name": "Fake"},
        )
        self.assertEqual(no_secret.status_code, 403)
        wrong_secret = self.client.post(
            "/api/auth/bootstrap",
            headers={"X-Setup-Token": "wrong-bootstrap-token-with-at-least-32-characters"},
            json={"username": "attacker", "password": "correct-horse-battery", "event_name": "Fake"},
        )
        self.assertEqual(wrong_secret.status_code, 403)
        second_admin = self.client.post(
            "/api/auth/bootstrap",
            headers={"X-Setup-Token": os.environ["STOCKROOM_BOOTSTRAP_TOKEN"]},
            json={"username": "attacker", "password": "correct-horse-battery", "event_name": "Fake"},
        )
        self.assertEqual(second_admin.status_code, 409)

    def test_cookie_session_rejects_untrusted_write_origin_and_logs_out(self):
        rejected = self.client.post(
            "/api/auth/logout",
            headers={"Origin": "https://attacker.example"},
        )
        self.assertEqual(rejected.status_code, 403)
        logout = self.client.post("/api/auth/logout")
        self.assertEqual(logout.status_code, 200, logout.text)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_session_cookie_is_secure_by_default(self):
        previous_secure_setting = os.environ.pop("STOCKROOM_COOKIE_SECURE", None)
        try:
            response = Response()
            set_session_cookie(response, "test-token")
        finally:
            if previous_secure_setting is not None:
                os.environ["STOCKROOM_COOKIE_SECURE"] = previous_secure_setting
        cookie = response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("secure", cookie)
        self.assertIn("samesite=strict", cookie)

    def test_transfer_sale_and_request_fulfillment_preserve_ledger_stock(self):
        self.assertEqual(self.set_opening().status_code, 200)
        movement = self.client.post(
            f"/api/events/{self.event_id}/movements",
            headers=self.admin_headers,
            json={"from_location": "MAIN", "to_location": "STAND1", "sku": "TEE-BLK-L", "quantity": 10},
        )
        self.assertEqual(movement.status_code, 201, movement.text)
        sale = self.client.post(
            f"/api/events/{self.event_id}/sales",
            headers=self.admin_headers,
            json={"location_id": "STAND1", "sku": "TEE-BLK-L", "quantity": 3},
        )
        self.assertEqual(sale.status_code, 201, sale.text)
        request = self.client.post(
            f"/api/events/{self.event_id}/requests",
            headers=self.admin_headers,
            json={"location_id": "STAND1", "sku": "TEE-BLK-L", "quantity": 5, "notes": "Replenish"},
        )
        self.assertEqual(request.status_code, 201, request.text)
        before = self.client.get(
            f"/api/events/{self.event_id}/snapshot", headers=self.admin_headers
        ).json()
        self.assertEqual(before["stock"]["MAIN"]["TEE-BLK-L"], 20)
        self.assertEqual(before["stock"]["STAND1"]["TEE-BLK-L"], 7)
        self.assertEqual(before["requests"][0]["status"], "PENDING")
        self.assertEqual(len(before["notifications"]), 1)
        self.assertEqual(before["movements"][0]["created_by"], "owner")
        request_id = request.json()["request_id"]
        fulfilled = self.client.post(
            f"/api/events/{self.event_id}/requests/{request_id}/fulfill",
            headers=self.admin_headers,
            json={"supplying_location": "MAIN"},
        )
        self.assertEqual(fulfilled.status_code, 200, fulfilled.text)
        after = self.client.get(
            f"/api/events/{self.event_id}/snapshot", headers=self.admin_headers
        ).json()
        self.assertEqual(after["stock"]["MAIN"]["TEE-BLK-L"], 15)
        self.assertEqual(after["stock"]["STAND1"]["TEE-BLK-L"], 12)
        self.assertEqual(after["requests"][0]["status"], "FULFILLED")
        self.assertEqual(len(after["movements"]), 2)

    def test_invalid_stock_operations_and_opening_lock_are_rejected(self):
        self.set_opening(quantity=4)
        transfer = self.client.post(
            f"/api/events/{self.event_id}/movements",
            headers=self.admin_headers,
            json={"from_location": "MAIN", "to_location": "STAND1", "sku": "TEE-BLK-L", "quantity": 5},
        )
        self.assertEqual(transfer.status_code, 409)
        zero = self.client.post(
            f"/api/events/{self.event_id}/sales",
            headers=self.admin_headers,
            json={"location_id": "MAIN", "sku": "TEE-BLK-L", "quantity": 0},
        )
        self.assertEqual(zero.status_code, 422)
        self.assertEqual(
            self.client.put(
                f"/api/events/{self.event_id}/opening-stock",
                headers=self.admin_headers,
                json={"location_id": "MAIN", "sku": "TEE-BLK-L", "quantity": 3},
            ).status_code,
            200,
        )
        self.client.post(
            f"/api/events/{self.event_id}/requests",
            headers=self.admin_headers,
            json={"location_id": "STAND1", "sku": "TEE-BLK-L", "quantity": 1},
        )
        locked = self.set_opening(quantity=8)
        self.assertEqual(locked.status_code, 409)

    def test_validation_and_duplicate_rejections_cover_edge_cases(self):
        blank_event = self.client.post(
            "/api/events",
            headers=self.admin_headers,
            json={"name": "   "},
        )
        self.assertEqual(blank_event.status_code, 422)
        duplicate_barcode = self.client.post(
            f"/api/events/{self.event_id}/products",
            headers=self.admin_headers,
            json={"sku": "HAT-S", "name": "Hat", "variant": "Small", "barcode": "123456"},
        )
        self.assertEqual(duplicate_barcode.status_code, 409)
        invalid_csv = self.client.post(
            f"/api/events/{self.event_id}/products/import",
            headers={**self.admin_headers, "Content-Type": "text/csv"},
            content="name,variant\nOnly Name,Only Variant\n",
        )
        self.assertEqual(invalid_csv.status_code, 422)
        request = self.client.post(
            f"/api/events/{self.event_id}/requests",
            headers=self.admin_headers,
            json={"location_id": "STAND1", "sku": "TEE-BLK-L", "quantity": 2, "notes": "Replenish"},
        )
        self.assertEqual(request.status_code, 201, request.text)
        already_cancelled = self.client.post(
            f"/api/events/{self.event_id}/requests/{request.json()['request_id']}/cancel",
            headers=self.admin_headers,
        )
        self.assertEqual(already_cancelled.status_code, 200)
        second_cancel = self.client.post(
            f"/api/events/{self.event_id}/requests/{request.json()['request_id']}/cancel",
            headers=self.admin_headers,
        )
        self.assertEqual(second_cancel.status_code, 409)
        missing_cancel = self.client.post(
            f"/api/events/{self.event_id}/requests/REQ-NOT-FOUND/cancel",
            headers=self.admin_headers,
        )
        self.assertEqual(missing_cancel.status_code, 404)

    def test_csv_import_enforces_product_field_limits(self):
        response = self.client.post(
            f"/api/events/{self.event_id}/products/import",
            headers={**self.admin_headers, "Content-Type": "text/csv"},
            content=(
                "sku,name,variant,barcode,description\n"
                f"{'S' * 81},Long SKU,One size,,\n"
                "VALID-CSV,Valid Product,One size,,\n"
                f"VALID-SECOND,Valid Product,One size,{'1' * 121},\n"
            ),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["imported"], ["VALID-CSV"])
        self.assertEqual(
            [error["row"] for error in response.json()["errors"]],
            [2, 4],
        )
        self.assertEqual(
            response.json()["errors"][0]["error"],
            "Invalid product fields: sku",
        )
        self.assertEqual(
            response.json()["errors"][1]["error"],
            "Invalid product fields: barcode",
        )

    def test_simultaneous_transfers_cannot_overspend_stock(self):
        self.set_opening(quantity=5)

        def transfer():
            return self.client.post(
                f"/api/events/{self.event_id}/movements",
                headers=self.admin_headers,
                json={"from_location": "MAIN", "to_location": "STAND1", "sku": "TEE-BLK-L", "quantity": 4},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: transfer(), range(2)))
        self.assertEqual(sorted(results), [201, 409])
        snapshot = self.client.get(
            f"/api/events/{self.event_id}/snapshot", headers=self.admin_headers
        ).json()
        self.assertEqual(snapshot["stock"]["MAIN"]["TEE-BLK-L"], 1)
        self.assertEqual(snapshot["stock"]["STAND1"]["TEE-BLK-L"], 4)

    def test_100_simultaneous_sales_are_limited_by_available_stock(self):
        self.set_opening(quantity=30)

        def sell_one():
            return self.client.post(
                f"/api/events/{self.event_id}/sales",
                headers=self.admin_headers,
                json={"location_id": "MAIN", "sku": "TEE-BLK-L", "quantity": 1},
            ).status_code

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(lambda _: sell_one(), range(100)))
        self.assertEqual(results.count(201), 30)
        self.assertEqual(results.count(409), 70)
        snapshot = self.client.get(
            f"/api/events/{self.event_id}/snapshot", headers=self.admin_headers
        ).json()
        self.assertEqual(snapshot["stock"]["MAIN"]["TEE-BLK-L"], 0)
        self.assertEqual(len(snapshot["sales"]), 30)

    def test_csv_import_multi_event_isolation_and_user_permissions(self):
        self.set_opening()
        staff_client = self.add_user("stand-staff", "STAFF")
        forbidden = staff_client.post(
            f"/api/events/{self.event_id}/products",
            json={"sku": "CAP", "name": "Cap", "variant": "One size"},
        )
        self.assertEqual(forbidden.status_code, 403)
        users = self.client.get("/api/users", headers=self.admin_headers).json()
        admin_id = next(user["user_id"] for user in users if user["username"] == "owner")
        disable_admin = staff_client.patch(
            f"/api/users/{admin_id}/active?active=false"
        )
        self.assertEqual(disable_admin.status_code, 403, disable_admin.text)
        self.assertEqual(
            next(user["active"] for user in self.client.get(
                "/api/users", headers=self.admin_headers
            ).json() if user["username"] == "owner"),
            1,
        )
        staff_id = next(user["user_id"] for user in users if user["username"] == "stand-staff")
        disable_staff = self.client.patch(
            f"/api/users/{staff_id}/active?active=false", headers=self.admin_headers
        )
        self.assertEqual(disable_staff.status_code, 200)
        enable_staff = self.client.patch(
            f"/api/users/{staff_id}/active?active=true", headers=self.admin_headers
        )
        self.assertEqual(enable_staff.status_code, 200)
        staff_report = staff_client.get(
            f"/api/events/{self.event_id}/report.csv"
        )
        self.assertEqual(staff_report.status_code, 403)
        manager_client = self.add_user("shift-manager", "MANAGER")
        manager_users = manager_client.get("/api/users")
        self.assertEqual(manager_users.status_code, 200)
        manager_disable = manager_client.patch(
            f"/api/users/{admin_id}/active?active=false"
        )
        self.assertEqual(manager_disable.status_code, 403)
        manager_report = manager_client.get(
            f"/api/events/{self.event_id}/report.csv"
        )
        self.assertEqual(manager_report.status_code, 200)
        created = self.client.post(
            f"/api/events/{self.event_id}/products/import",
            headers={**self.admin_headers, "Content-Type": "text/csv"},
            content="sku,name,variant,barcode\nHOODIE,Concert Hoodie,Green / M,98765\n",
        )
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(created.json()["imported"], ["HOODIE"])
        updated_product = self.client.patch(
            f"/api/events/{self.event_id}/products/HOODIE",
            headers=self.admin_headers,
            json={"name": "Updated Hoodie", "variant": "Green / M", "barcode": "98765"},
        )
        self.assertEqual(updated_product.status_code, 200, updated_product.text)
        updated_location = self.client.patch(
            f"/api/events/{self.event_id}/locations/STAND1",
            headers=self.admin_headers,
            json={"name": "North Stand"},
        )
        self.assertEqual(updated_location.status_code, 200, updated_location.text)
        event_response = self.client.post(
            "/api/events", headers=self.admin_headers, json={"name": "Second Event"}
        )
        self.assertEqual(event_response.status_code, 201)
        second_id = event_response.json()["event_id"]
        second = self.client.get(
            f"/api/events/{second_id}/snapshot", headers=self.admin_headers
        ).json()
        self.assertEqual(second["products"], [])
        self.assertEqual(len(second["locations"]), 0)

    def test_closing_count_reports_variance_and_exports_csv_and_pdf(self):
        self.set_opening(quantity=12)
        response = self.client.post(
            f"/api/events/{self.event_id}/closing-counts",
            headers=self.admin_headers,
            json={"location_id": "MAIN", "sku": "TEE-BLK-L", "physical_quantity": 9, "notes": "Three missing"},
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["expected_quantity"], 12)
        self.assertEqual(response.json()["variance"], -3)
        snapshot = self.client.get(
            f"/api/events/{self.event_id}/snapshot", headers=self.admin_headers
        ).json()
        self.assertEqual(snapshot["stock"]["MAIN"]["TEE-BLK-L"], 12)
        csv_report = self.client.get(
            f"/api/events/{self.event_id}/report.csv", headers=self.admin_headers
        )
        self.assertEqual(csv_report.status_code, 200)
        self.assertIn(b"Closing Count Location", csv_report.content)
        self.assertIn(b"Total Stock Movements,0", csv_report.content)
        self.assertIn(b"Main Stock,0,0,0,12", csv_report.content)
        pdf_report = self.client.get(
            f"/api/events/{self.event_id}/report.pdf", headers=self.admin_headers
        )
        self.assertEqual(pdf_report.status_code, 200, pdf_report.text)
        self.assertTrue(pdf_report.content.startswith(b"%PDF"))

    def test_product_barcode_is_trimmed_and_blank_values_are_optional(self):
        created = self.create_product(
            sku="BARCODE-TRIM",
            barcode="  0012345678905  ",
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["barcode"], "0012345678905")

        blank = self.create_product(sku="BARCODE-BLANK", barcode="   ")
        self.assertEqual(blank.status_code, 201, blank.text)
        self.assertIsNone(blank.json()["barcode"])
        another_blank = self.create_product(sku="BARCODE-ALSO-BLANK", barcode="")
        self.assertEqual(another_blank.status_code, 201, another_blank.text)
        self.assertIsNone(another_blank.json()["barcode"])

        snapshot = self.client.get(f"/api/events/{self.event_id}/snapshot").json()
        barcodes = {product["sku"]: product["barcode"] for product in snapshot["products"]}
        self.assertEqual(barcodes["BARCODE-TRIM"], "0012345678905")
        self.assertIsNone(barcodes["BARCODE-BLANK"])

    def test_duplicate_product_barcode_is_rejected_within_an_event(self):
        duplicate = self.create_product(sku="DUPLICATE-BARCODE")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(
            duplicate.json()["detail"],
            "SKU or barcode already exists in this event",
        )

    def test_barcode_duplicate_check_trims_outer_whitespace(self):
        duplicate = self.create_product(
            sku="WHITESPACE-DUPLICATE",
            barcode=" 123456 ",
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_product_barcode_update_collision_does_not_change_existing_values(self):
        created = self.create_product(sku="SECOND-PRODUCT", barcode="987654")
        self.assertEqual(created.status_code, 201, created.text)
        rejected = self.client.patch(
            f"/api/events/{self.event_id}/products/SECOND-PRODUCT",
            headers=self.admin_headers,
            json={"name": "Updated Product", "variant": "One size", "barcode": "123456"},
        )
        self.assertEqual(rejected.status_code, 409)

        snapshot = self.client.get(f"/api/events/{self.event_id}/snapshot").json()
        barcodes = {product["sku"]: product["barcode"] for product in snapshot["products"]}
        self.assertEqual(barcodes["TEE-BLK-L"], "123456")
        self.assertEqual(barcodes["SECOND-PRODUCT"], "987654")

    def test_product_barcode_can_be_kept_cleared_and_reassigned(self):
        created = self.create_product(sku="SECOND-PRODUCT", barcode="987654")
        self.assertEqual(created.status_code, 201, created.text)
        path = f"/api/events/{self.event_id}/products/SECOND-PRODUCT"
        retained = self.client.patch(
            path,
            headers=self.admin_headers,
            json={"name": "Renamed Product", "variant": "One size", "barcode": " 987654 "},
        )
        self.assertEqual(retained.status_code, 200, retained.text)
        self.assertEqual(retained.json()["barcode"], "987654")

        cleared = self.client.patch(
            path,
            headers=self.admin_headers,
            json={"name": "Renamed Product", "variant": "One size", "barcode": None},
        )
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertIsNone(cleared.json()["barcode"])

        reassigned = self.create_product(sku="THIRD-PRODUCT", barcode="987654")
        self.assertEqual(reassigned.status_code, 201, reassigned.text)

    def test_same_product_barcode_can_be_used_in_another_event(self):
        event = self.client.post(
            "/api/events",
            headers=self.admin_headers,
            json={"name": "Second Event"},
        )
        self.assertEqual(event.status_code, 201, event.text)
        response = self.client.post(
            f"/api/events/{event.json()['event_id']}/products",
            headers=self.admin_headers,
            json={
                "sku": "SAME-BARCODE",
                "name": "Same Barcode Product",
                "variant": "One size",
                "barcode": "123456",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)

    def test_csv_import_reports_duplicate_barcodes_per_row(self):
        response = self.client.post(
            f"/api/events/{self.event_id}/products/import",
            headers={**self.admin_headers, "Content-Type": "text/csv"},
            content=(
                "sku,name,variant,barcode\n"
                "CSV-EXISTING,Existing Barcode Product,One size,123456\n"
                "CSV-FIRST,First Product,One size,445566\n"
                "CSV-DUPLICATE,Duplicate Product,One size,445566\n"
                "CSV-BLANK,Blank Barcode Product,One size,   \n"
            ),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["imported"], ["CSV-FIRST", "CSV-BLANK"])
        self.assertEqual(len(response.json()["errors"]), 2)
        self.assertEqual([error["row"] for error in response.json()["errors"]], [2, 4])
        snapshot = self.client.get(f"/api/events/{self.event_id}/snapshot").json()
        imported = {product["sku"]: product["barcode"] for product in snapshot["products"]}
        self.assertIsNone(imported["CSV-BLANK"])

    def test_barcode_maximum_length_boundary_is_enforced(self):
        accepted = self.create_product(sku="BARCODE-MAX", barcode="8" * 120)
        self.assertEqual(accepted.status_code, 201, accepted.text)
        rejected = self.create_product(sku="BARCODE-TOO-LONG", barcode="8" * 121)
        self.assertEqual(rejected.status_code, 422, rejected.text)

    def test_route_role_rules(self):
        staff = self.add_user("role-staff", "STAFF")
        manager = self.add_user("role-manager", "MANAGER")
        anonymous_context = TestClient(
            self.client.app, headers={"Origin": "http://localhost:5173"}
        )
        anonymous = anonymous_context.__enter__()
        self.addCleanup(anonymous_context.__exit__, None, None, None)
        missing_event = "role-test-event-does-not-exist"
        bootstrap_token = os.environ["STOCKROOM_BOOTSTRAP_TOKEN"]

        routes = [
            (
                "GET /api/setup/status",
                "public",
                lambda client: client.get("/api/setup/status"),
            ),
            (
                "POST /api/auth/bootstrap",
                "public",
                lambda client: client.post(
                    "/api/auth/bootstrap",
                    headers={"X-Setup-Token": bootstrap_token},
                    json={
                        "username": "second-admin",
                        "password": "role-test-password",
                        "event_name": "Role Test Event",
                    },
                ),
            ),
            (
                "POST /api/auth/login",
                "public",
                lambda client: client.post(
                    "/api/auth/login",
                    json={"username": "owner", "password": "correct-horse-battery"},
                ),
            ),
            (
                "GET /api/auth/me",
                "user",
                lambda client: client.get("/api/auth/me"),
            ),
            (
                "GET /api/events",
                "user",
                lambda client: client.get("/api/events"),
            ),
            (
                "POST /api/events",
                "manager",
                lambda client: client.post(
                    "/api/events", json={"name": "Role Test Event"}
                ),
            ),
            (
                "GET /api/events/{event_id}/snapshot",
                "user",
                lambda client: client.get(
                    f"/api/events/{missing_event}/snapshot"
                ),
            ),
            (
                "PATCH /api/events/{event_id}/low-stock-threshold",
                "manager",
                lambda client: client.patch(
                    f"/api/events/{missing_event}/low-stock-threshold",
                    json={"quantity": 5},
                ),
            ),
            (
                "POST /api/events/{event_id}/notifications/{notification_id}/read",
                "user",
                lambda client: client.post(
                    f"/api/events/{missing_event}/notifications/missing/read"
                ),
            ),
            (
                "POST /api/events/{event_id}/products",
                "manager",
                lambda client: client.post(
                    f"/api/events/{missing_event}/products",
                    json={"sku": "ROLE", "name": "Role Test", "variant": "One size"},
                ),
            ),
            (
                "PATCH /api/events/{event_id}/products/{sku}",
                "manager",
                lambda client: client.patch(
                    f"/api/events/{missing_event}/products/ROLE",
                    json={"name": "Role Test", "variant": "One size"},
                ),
            ),
            (
                "POST /api/events/{event_id}/products/import",
                "manager",
                lambda client: client.post(
                    f"/api/events/{missing_event}/products/import",
                    headers={"Content-Type": "text/csv"},
                    content="sku,name,variant\nROLE,Role Test,One size\n",
                ),
            ),
            (
                "POST /api/events/{event_id}/locations",
                "manager",
                lambda client: client.post(
                    f"/api/events/{missing_event}/locations",
                    json={"location_id": "ROLE", "name": "Role Test"},
                ),
            ),
            (
                "PATCH /api/events/{event_id}/locations/{location_id}",
                "manager",
                lambda client: client.patch(
                    f"/api/events/{missing_event}/locations/ROLE",
                    json={"name": "Role Test"},
                ),
            ),
            (
                "PUT /api/events/{event_id}/opening-stock",
                "manager",
                lambda client: client.put(
                    f"/api/events/{missing_event}/opening-stock",
                    json={"location_id": "MAIN", "sku": "ROLE", "quantity": 1},
                ),
            ),
            (
                "POST /api/events/{event_id}/movements",
                "user",
                lambda client: client.post(
                    f"/api/events/{missing_event}/movements",
                    json={
                        "from_location": "MAIN",
                        "to_location": "STAND1",
                        "sku": "ROLE",
                        "quantity": 1,
                    },
                ),
            ),
            (
                "POST /api/events/{event_id}/sales",
                "user",
                lambda client: client.post(
                    f"/api/events/{missing_event}/sales",
                    json={"location_id": "MAIN", "sku": "ROLE", "quantity": 1},
                ),
            ),
            (
                "POST /api/events/{event_id}/closing-counts",
                "manager",
                lambda client: client.post(
                    f"/api/events/{missing_event}/closing-counts",
                    json={
                        "location_id": "MAIN",
                        "sku": "ROLE",
                        "physical_quantity": 1,
                    },
                ),
            ),
            (
                "POST /api/events/{event_id}/requests",
                "user",
                lambda client: client.post(
                    f"/api/events/{missing_event}/requests",
                    json={"location_id": "STAND1", "sku": "ROLE", "quantity": 1},
                ),
            ),
            (
                "POST /api/events/{event_id}/requests/{request_id}/fulfill",
                "manager",
                lambda client: client.post(
                    f"/api/events/{missing_event}/requests/REQ-MISSING/fulfill",
                    json={"supplying_location": "MAIN"},
                ),
            ),
            (
                "POST /api/events/{event_id}/requests/{request_id}/cancel",
                "manager",
                lambda client: client.post(
                    f"/api/events/{missing_event}/requests/REQ-MISSING/cancel"
                ),
            ),
            (
                "GET /api/events/{event_id}/report.csv",
                "manager",
                lambda client: client.get(
                    f"/api/events/{missing_event}/report.csv"
                ),
            ),
            (
                "GET /api/events/{event_id}/report.pdf",
                "manager",
                lambda client: client.get(
                    f"/api/events/{missing_event}/report.pdf"
                ),
            ),
            (
                "GET /api/users",
                "team_manager",
                lambda client: client.get("/api/users"),
            ),
            (
                "GET /api/teams",
                "team_manager",
                lambda client: client.get("/api/teams"),
            ),
            (
                "POST /api/teams",
                "team_manager",
                lambda client: client.post(
                    "/api/teams",
                    json={"name": "Manager-created team", "permissions": ["MANAGE_STOCK"]},
                ),
            ),
            (
                "POST /api/users",
                "admin",
                lambda client: client.post(
                    "/api/users",
                    json={
                        "username": "role-created",
                        "password": "role-created-password",
                        "role": "STAFF",
                    },
                ),
            ),
            (
                "PATCH /api/users/{user_id}/active",
                "admin",
                lambda client: client.patch(
                    "/api/users/role-user-does-not-exist/active?active=false"
                ),
            ),
            (
                "POST /api/auth/logout",
                "user",
                lambda client: client.post("/api/auth/logout"),
            ),
        ]
        role_clients = {
            "staff": staff,
            "manager": manager,
            "admin": self.client,
        }
        allowed_roles = {
            "user": {"staff", "manager", "admin"},
            "manager": {"manager", "admin"},
            "team_manager": {"manager", "admin"},
            "admin": {"admin"},
        }

        for route, rule, request in routes:
            with self.subTest(route=route):
                if rule == "public":
                    response = request(anonymous)
                    self.assertNotIn(response.status_code, (401, 403), response.text)
                    if route == "POST /api/auth/login":
                        self.assertEqual(response.status_code, 200, response.text)
                        anonymous.cookies.clear()
                    if route == "POST /api/auth/bootstrap":
                        self.assertEqual(response.status_code, 409, response.text)
                    continue

                response = request(anonymous)
                self.assertEqual(response.status_code, 401, response.text)
                for role, client in role_clients.items():
                    with self.subTest(role=role):
                        response = request(client)
                        if role in allowed_roles[rule]:
                            self.assertNotIn(
                                response.status_code, (401, 403), response.text
                            )
                        else:
                            self.assertEqual(response.status_code, 403, response.text)

    def test_team_permissions_are_effective_but_cannot_grant_account_admin(self):
        created_team = self.client.post(
            "/api/teams",
            headers=self.admin_headers,
            json={
                "name": "Stock Operations",
                "description": "Manage event stock",
                "permissions": ["MANAGE_STOCK", "VIEW_REPORTS"],
            },
        )
        self.assertEqual(created_team.status_code, 201, created_team.text)
        team_id = created_team.json()["team_id"]
        user_response = self.client.post(
            "/api/users",
            headers=self.admin_headers,
            json={
                "username": "team-stock-user",
                "password": "team-stock-password",
                "role": "STAFF",
                "team_id": team_id,
            },
        )
        self.assertEqual(user_response.status_code, 201, user_response.text)
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as team_client:
            login = team_client.post(
                "/api/auth/login",
                json={
                    "username": "team-stock-user",
                    "password": "team-stock-password",
                },
            )
            self.assertEqual(login.status_code, 200, login.text)
            self.assertIn("MANAGE_STOCK", login.json()["user"]["permissions"])
            self.assertEqual(team_client.get("/api/events").status_code, 200)
            self.assertEqual(
                team_client.post(
                    f"/api/events/{self.event_id}/products",
                    json={"sku": "TEAM-SKU", "name": "Team Item", "variant": "One size"},
                ).status_code,
                201,
            )
            self.assertEqual(
                team_client.get(f"/api/events/{self.event_id}/report.csv").status_code,
                200,
            )
            self.assertEqual(team_client.get("/api/users").status_code, 403)
            self.assertEqual(team_client.post("/api/teams", json={"name": "No"}).status_code, 403)
        invalid_team = self.client.post(
            "/api/teams",
            headers=self.admin_headers,
            json={"name": "Unsafe Team", "permissions": ["MANAGE_USERS"]},
        )
        self.assertEqual(invalid_team.status_code, 422)

    def test_stock_request_notifications_are_routed_to_team_and_read_per_user(self):
        team = self.client.post(
            "/api/teams",
            headers=self.admin_headers,
            json={
                "name": "Main Stock",
                "permissions": ["RECEIVE_NOTIFICATIONS"],
            },
        )
        self.assertEqual(team.status_code, 201, team.text)
        team_id = team.json()["team_id"]
        user_response = self.client.post(
            "/api/users",
            headers=self.admin_headers,
            json={
                "username": "team-notify-user",
                "password": "team-notify-password",
                "role": "STAFF",
                "team_id": team_id,
            },
        )
        self.assertEqual(user_response.status_code, 201, user_response.text)
        other_client = self.add_user("other-notify-user", "STAFF")
        with TestClient(app, headers={"Origin": "http://localhost:5173"}) as team_client:
            login = team_client.post(
                "/api/auth/login",
                json={
                    "username": "team-notify-user",
                    "password": "team-notify-password",
                },
            )
            self.assertEqual(login.status_code, 200, login.text)
            team_setting = self.client.patch(
                f"/api/events/{self.event_id}/notification-team",
                headers=self.admin_headers,
                json={"team_id": team_id},
            )
            self.assertEqual(team_setting.status_code, 200, team_setting.text)
            request = self.client.post(
                f"/api/events/{self.event_id}/requests",
                headers=self.admin_headers,
                json={"location_id": "STAND1", "sku": "TEE-BLK-L", "quantity": 2},
            )
            self.assertEqual(request.status_code, 201, request.text)
            team_snapshot = team_client.get(
                f"/api/events/{self.event_id}/snapshot"
            ).json()
            other_snapshot = other_client.get(
                f"/api/events/{self.event_id}/snapshot"
            ).json()
            self.assertEqual(len(team_snapshot["notifications"]), 1)
            self.assertEqual(other_snapshot["notifications"], [])
            notification_id = team_snapshot["notifications"][0]["notification_id"]
            rejected_read = other_client.post(
                f"/api/events/{self.event_id}/notifications/{notification_id}/read"
            )
            self.assertEqual(rejected_read.status_code, 404)
            marked = team_client.post(
                f"/api/events/{self.event_id}/notifications/{notification_id}/read"
            )
            self.assertEqual(marked.status_code, 200, marked.text)
            refreshed = team_client.get(
                f"/api/events/{self.event_id}/snapshot"
            ).json()
            self.assertIsNotNone(refreshed["notifications"][0]["read_at"])

    def test_managers_can_assign_teams_without_administering_accounts(self):
        team = self.client.post(
            "/api/teams",
            headers=self.admin_headers,
            json={"name": "Stand Team", "permissions": ["RECORD_ACTIVITY"]},
        )
        self.assertEqual(team.status_code, 201, team.text)
        team_id = team.json()["team_id"]
        staff = self.client.post(
            "/api/users",
            headers=self.admin_headers,
            json={
                "username": "assignable-staff",
                "password": "assignable-password",
                "role": "STAFF",
            },
        )
        self.assertEqual(staff.status_code, 201, staff.text)
        manager = self.add_user("team-manager", "MANAGER")
        assigned = manager.patch(
            f"/api/users/{staff.json()['user_id']}/team",
            json={"team_id": team_id},
        )
        self.assertEqual(assigned.status_code, 200, assigned.text)
        user_list = manager.get("/api/users")
        self.assertEqual(user_list.status_code, 200, user_list.text)
        assigned_user = next(
            item for item in user_list.json()
            if item["user_id"] == staff.json()["user_id"]
        )
        self.assertEqual(assigned_user["team_id"], team_id)
        self.assertEqual(
            manager.patch(
                f"/api/users/{staff.json()['user_id']}/active?active=false"
            ).status_code,
            403,
        )
        self.assertEqual(
            manager.post(
                "/api/users",
                json={
                    "username": "not-allowed",
                    "password": "not-allowed-password",
                    "role": "STAFF",
                },
            ).status_code,
            403,
        )

    def test_closed_and_archived_event_rules_and_lifecycle_audit(self):
        request = self.client.post(
            f"/api/events/{self.event_id}/requests",
            headers=self.admin_headers,
            json={"location_id": "STAND1", "sku": "TEE-BLK-L", "quantity": 1},
        )
        self.assertEqual(request.status_code, 201, request.text)
        blocked_close = self.client.patch(
            f"/api/events/{self.event_id}/status",
            headers=self.admin_headers,
            json={"status": "CLOSED"},
        )
        self.assertEqual(blocked_close.status_code, 409)
        cancelled = self.client.post(
            f"/api/events/{self.event_id}/requests/{request.json()['request_id']}/cancel",
            headers=self.admin_headers,
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        closed = self.client.patch(
            f"/api/events/{self.event_id}/status",
            headers=self.admin_headers,
            json={"status": "CLOSED"},
        )
        self.assertEqual(closed.status_code, 200, closed.text)
        blocked_sale = self.client.post(
            f"/api/events/{self.event_id}/sales",
            headers=self.admin_headers,
            json={"location_id": "MAIN", "sku": "TEE-BLK-L", "quantity": 1},
        )
        self.assertEqual(blocked_sale.status_code, 409)
        closing_count = self.client.post(
            f"/api/events/{self.event_id}/closing-counts",
            headers=self.admin_headers,
            json={"location_id": "MAIN", "sku": "TEE-BLK-L", "physical_quantity": 0},
        )
        self.assertEqual(closing_count.status_code, 201, closing_count.text)
        self.assertEqual(
            self.client.get(
                f"/api/events/{self.event_id}/report.csv",
                headers=self.admin_headers,
            ).status_code,
            200,
        )
        reopened = self.client.patch(
            f"/api/events/{self.event_id}/status",
            headers=self.admin_headers,
            json={"status": "OPEN"},
        )
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.client.patch(
            f"/api/events/{self.event_id}/status",
            headers=self.admin_headers,
            json={"status": "CLOSED"},
        )
        archived = self.client.post(
            f"/api/events/{self.event_id}/archive",
            headers=self.admin_headers,
        )
        self.assertEqual(archived.status_code, 200, archived.text)
        self.assertEqual(
            self.client.patch(
                f"/api/events/{self.event_id}/status",
                headers=self.admin_headers,
                json={"status": "OPEN"},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                f"/api/events/{self.event_id}/closing-counts",
                headers=self.admin_headers,
                json={"location_id": "MAIN", "sku": "TEE-BLK-L", "physical_quantity": 0},
            ).status_code,
            409,
        )
        snapshot = self.client.get(
            f"/api/events/{self.event_id}/snapshot",
            headers=self.admin_headers,
        ).json()
        self.assertEqual(
            [entry["action"] for entry in snapshot["event_history"]],
            ["ARCHIVED", "CLOSED", "REOPENED", "CLOSED"],
        )
        self.assertTrue(snapshot["event"]["archived_at"])
