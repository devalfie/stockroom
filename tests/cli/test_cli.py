from concurrent.futures import ThreadPoolExecutor

from cli.seed_mock_data import seed_mock_data
from cli.system import MerchandiseSystem
from tests.cli.support import CliIntegrationCase
from tests.database.support import create_event


class CliIntegrationTests(CliIntegrationCase):
    def test_cli_updates_the_same_event_inventory_as_shared_postgres(self):
        self.system.record_movement("MAIN", "STAND1", "TSHIRT-BLACK-L", 10)
        self.system.record_sale("STAND1", "TSHIRT-BLACK-L", 3)

        reopened = MerchandiseSystem(self.event["event_id"], self.pool)
        try:
            self.assertEqual(
                reopened.get_calculated_stock("MAIN", "TSHIRT-BLACK-L"), 20
            )
            self.assertEqual(
                reopened.get_calculated_stock("STAND1", "TSHIRT-BLACK-L"), 7
            )
        finally:
            reopened.close()

    def test_request_fulfillment_and_cancellation_use_shared_ledger(self):
        request = self.system.raise_request("STAND1", "TSHIRT-BLACK-L", 5)
        self.assertEqual(self.system.get_calculated_stock("MAIN", "TSHIRT-BLACK-L"), 30)
        self.system.fulfill_request(request.request_id, "MAIN")
        self.assertEqual(self.system.get_calculated_stock("MAIN", "TSHIRT-BLACK-L"), 25)
        self.assertEqual(self.system.get_calculated_stock("STAND1", "TSHIRT-BLACK-L"), 5)
        self.assertEqual(self.system.requests[0].status, "FULFILLED")

        pending = self.system.raise_request("STAND1", "TSHIRT-BLACK-L", 2)
        self.system.cancel_request(pending.request_id)
        self.assertEqual(self.system.requests[-1].status, "CANCELLED")

    def test_opening_stock_is_locked_after_activity(self):
        self.system.record_sale("MAIN", "TSHIRT-BLACK-L", 1)
        with self.assertRaisesRegex(ValueError, "activity"):
            self.system.set_opening_stock("MAIN", "TSHIRT-BLACK-L", 100)

    def test_invalid_cli_values_fail_before_writing_to_ledger(self):
        with self.assertRaisesRegex(ValueError, "required"):
            self.system.add_product("   ", "Tour T-Shirt", "Black / Large")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.system.add_location("MAIN", "Duplicate Main")
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            self.system.record_sale("MAIN", "TSHIRT-BLACK-L", 0)
        with self.assertRaisesRegex(ValueError, "cannot transfer stock"):
            self.system.record_movement("MAIN", "MAIN", "TSHIRT-BLACK-L", 1)
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            self.system.raise_request("STAND1", "TSHIRT-BLACK-L", 0)
        with self.assertRaisesRegex(ValueError, "not pending"):
            self.system.cancel_request("REQ-DOES-NOT-EXIST")

    def test_100_concurrent_cli_sales_cannot_overspend(self):
        def sell_one():
            try:
                self.system.record_sale("MAIN", "TSHIRT-BLACK-L", 1)
                return "sold"
            except ValueError as error:
                if "does not have enough stock" in str(error):
                    return "unavailable"
                raise

        with ThreadPoolExecutor(max_workers=100) as pool:
            results = list(pool.map(lambda _: sell_one(), range(100)))
        self.assertEqual(results.count("sold"), 30)
        self.assertEqual(results.count("unavailable"), 70)
        self.assertEqual(self.system.get_calculated_stock("MAIN", "TSHIRT-BLACK-L"), 0)

    def test_mock_seeder_uses_an_empty_shared_event(self):
        demo_event = create_event(self.pool, "Demo event")
        seed_mock_data(demo_event["event_id"], self.pool)
        demo = MerchandiseSystem(demo_event["event_id"], self.pool)
        try:
            totals = {
                location: sum(
                    demo.get_calculated_stock(location, sku) for sku in demo.products
                )
                for location in demo.locations
            }
            self.assertEqual(totals, {"MAIN": 85, "STAND1": 32, "STAND2": 9, "VIP": 9})
            self.assertEqual(len(demo.movements), 6)
            self.assertEqual(len(demo.sales), 4)
            self.assertEqual(len(demo.requests), 3)
        finally:
            demo.close()
        with self.assertRaisesRegex(RuntimeError, "not empty"):
            seed_mock_data(demo_event["event_id"], self.pool)
