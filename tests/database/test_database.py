import os
import unittest
import uuid

from psycopg.errors import ForeignKeyViolation, ReadOnlySqlTransaction, UniqueViolation
from psycopg import sql

from backend.database import apply_schema_migrations, initialize, open_pool, read_transaction
from backend.stock import event_activity_exists
from tests.database.support import DatabaseIntegrationCase


class DatabaseConfigurationTests(unittest.TestCase):
    def test_missing_database_url_is_reported(self):
        previous_url = os.environ.pop("DATABASE_URL", None)
        try:
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL"):
                open_pool()
        finally:
            if previous_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous_url


class PostgreSQLDatabaseTests(DatabaseIntegrationCase):
    def test_read_transactions_are_repeatable_read_and_read_only(self):
        with self.pool.connection() as connection:
            with read_transaction(connection):
                isolation = connection.execute(
                    "SHOW transaction_isolation"
                ).fetchone()
                read_only = connection.execute(
                    "SHOW transaction_read_only"
                ).fetchone()
                self.assertEqual(isolation["transaction_isolation"], "repeatable read")
                self.assertEqual(read_only["transaction_read_only"], "on")

            with self.assertRaises(ReadOnlySqlTransaction):
                with read_transaction(connection):
                    connection.execute(
                        "INSERT INTO app_settings(key, value) VALUES ('unexpected', 'write')"
                    )

    def test_schema_initialization_is_idempotent_and_has_indexes(self):
        initialize(self.pool)
        with self.pool.connection() as connection:
            tables = {
                row["table_name"]
                for row in connection.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema()"
                )
            }
            indexes = {
                row["indexname"]
                for row in connection.execute(
                    "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
                )
            }
        self.assertTrue(
            {
                "app_events",
                "app_users",
                "app_teams",
                "app_products",
                "app_locations",
                "app_opening_stock",
                "app_movements",
                "app_sales",
                "app_requests",
                "app_notifications",
                "app_closing_counts",
                "app_event_history",
                "app_schema_migrations",
            }
            <= tables
        )
        self.assertIn("app_users_username_lower", indexes)
        self.assertIn("app_movements_from_stock", indexes)
        self.assertIn("app_movements_to_stock", indexes)
        self.assertIn("app_sales_stock", indexes)

    def test_schema_migration_upgrades_legacy_tables_idempotently(self):
        schema_name = f"legacy_{uuid.uuid4().hex}"
        with self.pool.connection() as connection:
            connection.execute(
                sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema_name))
            )
            try:
                connection.execute(
                    sql.SQL("SET search_path TO {}").format(sql.Identifier(schema_name))
                )
                with connection.transaction():
                    connection.execute(
                        "CREATE TABLE app_teams (team_id TEXT PRIMARY KEY)"
                    )
                    connection.execute(
                        "CREATE TABLE app_events ("
                        "event_id TEXT PRIMARY KEY, name TEXT NOT NULL, "
                        "status TEXT NOT NULL, low_stock_threshold INTEGER NOT NULL, "
                        "created_at TEXT NOT NULL, created_by TEXT)"
                    )
                    connection.execute(
                        "CREATE TABLE app_users ("
                        "user_id TEXT PRIMARY KEY, username TEXT NOT NULL, "
                        "password_hash TEXT NOT NULL, role TEXT NOT NULL, "
                        "active BOOLEAN NOT NULL DEFAULT TRUE, created_at TEXT NOT NULL)"
                    )
                    connection.execute(
                        "CREATE TABLE app_notifications ("
                        "notification_id TEXT PRIMARY KEY, event_id TEXT NOT NULL, "
                        "kind TEXT NOT NULL, message TEXT NOT NULL, "
                        "created_at TEXT NOT NULL, created_by TEXT)"
                    )
                    apply_schema_migrations(connection)
                    apply_schema_migrations(connection)
                    columns = {
                        (row["table_name"], row["column_name"])
                        for row in connection.execute(
                            "SELECT table_name, column_name FROM information_schema.columns "
                            "WHERE table_schema = current_schema()"
                        )
                    }
                    versions = connection.execute(
                        "SELECT version FROM app_schema_migrations"
                    ).fetchall()
                self.assertTrue(
                    {
                        ("app_events", "notification_team_id"),
                        ("app_events", "archived_at"),
                        ("app_users", "team_id"),
                        ("app_notifications", "target_team_id"),
                    }
                    <= columns
                )
                self.assertEqual([row["version"] for row in versions], [1])
            finally:
                connection.execute("SET search_path TO public")
                connection.execute(
                    sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema_name))
                )

    def test_username_uniqueness_ignores_case(self):
        user_id = str(uuid.uuid4())
        with self.pool.connection() as connection:
            connection.execute(
                "INSERT INTO app_users(user_id, username, password_hash, role, created_at) "
                "VALUES (%s, 'StockManager', 'hash', 'ADMIN', 'now')",
                (user_id,),
            )
            with self.assertRaises(UniqueViolation):
                connection.execute(
                    "INSERT INTO app_users(user_id, username, password_hash, role, created_at) "
                    "VALUES (%s, 'stockmanager', 'hash', 'STAFF', 'now')",
                    (str(uuid.uuid4()),),
                )

    def test_shared_event_foreign_keys_reject_orphan_stock_rows(self):
        with self.pool.connection() as connection:
            with self.assertRaises(ForeignKeyViolation):
                connection.execute(
                    "INSERT INTO app_products(event_id, sku, name, variant) "
                    "VALUES ('missing-event', 'SKU', 'Product', 'One size')"
                )

    def test_activity_guard_only_turns_on_after_real_event_activity(self):
        with self.pool.connection() as connection:
            connection.execute(
                "INSERT INTO app_events(event_id, name, status, low_stock_threshold, created_at) "
                "VALUES ('event-activity', 'Edge Case Event', 'OPEN', 5, 'now')"
            )
            connection.execute(
                "INSERT INTO app_products(event_id, sku, name, variant) "
                "VALUES ('event-activity', 'TTY-BLK-L', 'Tour Tee', 'Black / Large')"
            )
            connection.execute(
                "INSERT INTO app_locations(event_id, location_id, name) "
                "VALUES ('event-activity', 'MAIN', 'Main Stock')"
            )
            connection.execute(
                "INSERT INTO app_opening_stock(event_id, location_id, sku, quantity) "
                "VALUES ('event-activity', 'MAIN', 'TTY-BLK-L', 4)"
            )
            self.assertFalse(event_activity_exists(connection, 'event-activity'))
            connection.execute(
                "INSERT INTO app_sales(event_id, sale_id, timestamp, location_id, product_sku, quantity) "
                "VALUES ('event-activity', 'SALE-1', '2026-01-01T00:00:00Z', 'MAIN', 'TTY-BLK-L', 1)"
            )
            self.assertTrue(event_activity_exists(connection, 'event-activity'))
