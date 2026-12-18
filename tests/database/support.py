from __future__ import annotations

import os
import unittest
import uuid
from typing import Any

from psycopg.conninfo import conninfo_to_dict
from psycopg_pool import ConnectionPool

from backend.database import initialize, open_pool

TEST_DATABASE_URL = os.getenv("STOCKROOM_TEST_DATABASE_URL")


def create_test_pool() -> ConnectionPool:
    if not TEST_DATABASE_URL:
        raise RuntimeError(
            "Set STOCKROOM_TEST_DATABASE_URL to a dedicated, disposable PostgreSQL database"
        )
    database_name = conninfo_to_dict(TEST_DATABASE_URL).get("dbname", "")
    if not database_name.lower().endswith("_test"):
        raise RuntimeError(
            "STOCKROOM_TEST_DATABASE_URL must target a database whose name ends in _test"
        )
    pool = open_pool(TEST_DATABASE_URL)
    initialize(pool)
    return pool


def reset_test_database(pool: ConnectionPool) -> None:
    with pool.connection() as connection:
        with connection.transaction():
            connection.execute(
                "TRUNCATE app_events, app_users, app_teams, app_settings CASCADE"
            )


def create_event(
    pool: ConnectionPool, name: str = "Test event"
) -> dict[str, Any]:
    event_id = str(uuid.uuid4())
    with pool.connection() as connection:
        connection.execute(
            "INSERT INTO app_events(event_id, name, status, low_stock_threshold, created_at) "
            "VALUES (%s, %s, 'OPEN', 5, CURRENT_TIMESTAMP::text)",
            (event_id, name),
        )
    return {"event_id": event_id, "name": name}


@unittest.skipUnless(
    TEST_DATABASE_URL,
    "Set STOCKROOM_TEST_DATABASE_URL to a dedicated disposable PostgreSQL database",
)
class DatabaseIntegrationCase(unittest.TestCase):
    def setUp(self):
        self.pool = create_test_pool()
        reset_test_database(self.pool)
        self.addCleanup(self.pool.close)
