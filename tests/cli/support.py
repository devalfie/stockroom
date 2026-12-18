import unittest

from cli.system import MerchandiseSystem
from tests.database.support import (
    TEST_DATABASE_URL,
    create_event,
    create_test_pool,
    reset_test_database,
)


@unittest.skipUnless(
    TEST_DATABASE_URL,
    "Set STOCKROOM_TEST_DATABASE_URL to a dedicated disposable PostgreSQL database",
)
class CliIntegrationCase(unittest.TestCase):
    def setUp(self):
        self.pool = create_test_pool()
        reset_test_database(self.pool)
        self.event = create_event(self.pool)
        self.system = MerchandiseSystem(self.event["event_id"], self.pool)
        self.system.add_product("TSHIRT-BLACK-L", "Tour T-Shirt", "Black / Large")
        self.system.add_location("MAIN", "Main Stock")
        self.system.add_location("STAND1", "Stand 1")
        self.system.set_opening_stock("MAIN", "TSHIRT-BLACK-L", 30)
        self.addCleanup(self.pool.close)
        self.addCleanup(self.system.close)
