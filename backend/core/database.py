"""Database schema bootstrap, connection pool setup, and migration logic."""

from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator, LiteralString

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.core.config import (
    database_pool_max,
    database_pool_min,
    database_url as get_database_url,
)

# The schema defines the core event, stock, and user tables used by every stockroom run.
# Each migration is stored in app_schema_migrations so schema updates are repeatable and safe.
SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS app_teams (
        team_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        permissions TEXT[] NOT NULL DEFAULT '{}',
        created_by TEXT
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS app_teams_name_lower ON app_teams (lower(name))",
    """
    CREATE TABLE IF NOT EXISTS app_events (
        event_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('OPEN', 'CLOSED')),
        low_stock_threshold INTEGER NOT NULL DEFAULT 5 CHECK (low_stock_threshold >= 0),
        notification_team_id TEXT REFERENCES app_teams(team_id),
        archived_at TEXT,
        created_at TEXT NOT NULL,
        created_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_users (
        user_id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('ADMIN', 'MANAGER', 'STAFF')),
        team_id TEXT REFERENCES app_teams(team_id),
        active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS app_users_username_lower ON app_users (lower(username))",
    """
    CREATE TABLE IF NOT EXISTS app_products (
        event_id TEXT NOT NULL REFERENCES app_events(event_id),
        sku TEXT NOT NULL,
        name TEXT NOT NULL,
        variant TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        barcode TEXT,
        created_by TEXT,
        PRIMARY KEY (event_id, sku),
        UNIQUE (event_id, barcode)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_locations (
        event_id TEXT NOT NULL REFERENCES app_events(event_id),
        location_id TEXT NOT NULL,
        name TEXT NOT NULL,
        created_by TEXT,
        PRIMARY KEY (event_id, location_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_opening_stock (
        event_id TEXT NOT NULL,
        location_id TEXT NOT NULL,
        sku TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity >= 0),
        created_by TEXT,
        PRIMARY KEY (event_id, location_id, sku),
        FOREIGN KEY (event_id, location_id) REFERENCES app_locations(event_id, location_id),
        FOREIGN KEY (event_id, sku) REFERENCES app_products(event_id, sku)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_movements (
        event_id TEXT NOT NULL,
        movement_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        product_sku TEXT NOT NULL,
        from_location TEXT NOT NULL,
        to_location TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        notes TEXT NOT NULL DEFAULT '',
        created_by TEXT,
        PRIMARY KEY (event_id, movement_id),
        CHECK (from_location <> to_location),
        FOREIGN KEY (event_id, product_sku) REFERENCES app_products(event_id, sku),
        FOREIGN KEY (event_id, from_location) REFERENCES app_locations(event_id, location_id),
        FOREIGN KEY (event_id, to_location) REFERENCES app_locations(event_id, location_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_sales (
        event_id TEXT NOT NULL,
        sale_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        location_id TEXT NOT NULL,
        product_sku TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        notes TEXT NOT NULL DEFAULT '',
        created_by TEXT,
        PRIMARY KEY (event_id, sale_id),
        FOREIGN KEY (event_id, location_id) REFERENCES app_locations(event_id, location_id),
        FOREIGN KEY (event_id, product_sku) REFERENCES app_products(event_id, sku)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_requests (
        event_id TEXT NOT NULL,
        request_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        requesting_location TEXT NOT NULL,
        product_sku TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        status TEXT NOT NULL CHECK (status IN ('PENDING', 'FULFILLED', 'CANCELLED')),
        notes TEXT NOT NULL DEFAULT '',
        fulfilled_from TEXT,
        created_by TEXT,
        fulfilled_by TEXT,
        PRIMARY KEY (event_id, request_id),
        FOREIGN KEY (event_id, requesting_location) REFERENCES app_locations(event_id, location_id),
        FOREIGN KEY (event_id, product_sku) REFERENCES app_products(event_id, sku),
        FOREIGN KEY (event_id, fulfilled_from) REFERENCES app_locations(event_id, location_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_notifications (
        notification_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL REFERENCES app_events(event_id),
        kind TEXT NOT NULL,
        message TEXT NOT NULL,
        target_team_id TEXT REFERENCES app_teams(team_id),
        created_at TEXT NOT NULL,
        created_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_notification_reads (
        notification_id TEXT NOT NULL REFERENCES app_notifications(notification_id),
        user_id TEXT NOT NULL REFERENCES app_users(user_id),
        read_at TEXT NOT NULL,
        PRIMARY KEY (notification_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_event_history (
        history_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL REFERENCES app_events(event_id),
        action TEXT NOT NULL CHECK (action IN ('CLOSED', 'REOPENED', 'ARCHIVED')),
        actor_id TEXT NOT NULL REFERENCES app_users(user_id),
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_closing_counts (
        count_id TEXT PRIMARY KEY,
        event_id TEXT NOT NULL,
        location_id TEXT NOT NULL,
        product_sku TEXT NOT NULL,
        expected_quantity INTEGER NOT NULL,
        physical_quantity INTEGER NOT NULL CHECK (physical_quantity >= 0),
        variance INTEGER NOT NULL,
        timestamp TEXT NOT NULL,
        notes TEXT NOT NULL DEFAULT '',
        created_by TEXT NOT NULL,
        FOREIGN KEY (event_id, location_id) REFERENCES app_locations(event_id, location_id),
        FOREIGN KEY (event_id, product_sku) REFERENCES app_products(event_id, sku)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS app_movements_event_time ON app_movements(event_id, timestamp)",
    "CREATE INDEX IF NOT EXISTS app_movements_from_stock ON app_movements(event_id, from_location, product_sku)",
    "CREATE INDEX IF NOT EXISTS app_movements_to_stock ON app_movements(event_id, to_location, product_sku)",
    "CREATE INDEX IF NOT EXISTS app_sales_event_time ON app_sales(event_id, timestamp)",
    "CREATE INDEX IF NOT EXISTS app_sales_stock ON app_sales(event_id, location_id, product_sku)",
    "CREATE INDEX IF NOT EXISTS app_sales_product ON app_sales(event_id, product_sku)",
    "CREATE INDEX IF NOT EXISTS app_requests_event_time ON app_requests(event_id, timestamp)",
    "CREATE INDEX IF NOT EXISTS app_notifications_event_time ON app_notifications(event_id, created_at)",
    "CREATE INDEX IF NOT EXISTS app_closing_counts_event_time ON app_closing_counts(event_id, timestamp)",
    "CREATE INDEX IF NOT EXISTS app_event_history_event_time ON app_event_history(event_id, created_at)",
)

MIGRATIONS: tuple[tuple[int, tuple[LiteralString, ...]], ...] = (
    (
        1,
        (
            "ALTER TABLE app_events ADD COLUMN IF NOT EXISTS notification_team_id TEXT",
            "ALTER TABLE app_events ADD COLUMN IF NOT EXISTS archived_at TEXT",
            "ALTER TABLE app_users ADD COLUMN IF NOT EXISTS team_id TEXT REFERENCES app_teams(team_id)",
            "ALTER TABLE app_notifications ADD COLUMN IF NOT EXISTS target_team_id TEXT REFERENCES app_teams(team_id)",
        ),
    ),
)

DatabasePool = ConnectionPool[Connection[dict[str, Any]]]

DB_POOL: DatabasePool | None = None


def open_pool(
    database_url: str | None = None,
    *,
    min_size: int | None = None,
    max_size: int | None = None,
) -> DatabasePool:
    url = get_database_url(database_url)
    if not url:
        raise RuntimeError("Set DATABASE_URL to a PostgreSQL connection string")
    minimum = database_pool_min(min_size)
    maximum = database_pool_max(max_size)
    if minimum < 1 or maximum < minimum:
        raise ValueError("STOCKROOM_DB_POOL_MIN/MAX must satisfy 1 <= min <= max")
    pool: DatabasePool = ConnectionPool(
        conninfo=url,
        min_size=minimum,
        max_size=maximum,
        timeout=30,
        kwargs={"autocommit": True, "row_factory": dict_row},
        open=False,
    )
    pool.open(wait=True)
    return pool


def initialize(pool: DatabasePool) -> None:
    # A transaction lock prevents concurrent startup jobs from creating competing schema state.
    with pool.connection() as connection, connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(741923850162)")
        for statement in SCHEMA:
            connection.execute(statement)
        apply_schema_migrations(connection)


def apply_schema_migrations(connection: Connection[dict[str, Any]]) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS app_schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {
        row["version"]
        for row in connection.execute("SELECT version FROM app_schema_migrations")
    }
    for version, statements in MIGRATIONS:
        if version in applied:
            continue
        for statement in statements:
            connection.execute(sql.SQL(statement))
        connection.execute(
            "INSERT INTO app_schema_migrations(version, applied_at) VALUES (%s, %s)",
            (version, datetime.now(timezone.utc).isoformat()),
        )


def set_pool(pool: DatabasePool | None) -> None:
    global DB_POOL
    DB_POOL = pool


def get_pool() -> DatabasePool:
    if DB_POOL is None:
        raise RuntimeError("Database connection pool is not initialized")
    return DB_POOL


@contextmanager
def transaction(connection: Connection[Any]) -> Generator[None, None, None]:
    with connection.transaction():
        yield


@contextmanager
def read_transaction(connection: Connection[dict[str, Any]]) -> Generator[None, None, None]:
    with connection.transaction():
        connection.execute(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        yield
