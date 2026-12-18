from __future__ import annotations

import os
import random
import secrets
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[1]
LOCATION_COUNT = 10
TRANSACTION_COUNT = 3000
PRODUCT_COUNT = 30
OPENING_QUANTITY = 1000


def create_database(admin_url: str, database_name: str) -> str:
    database_url = make_conninfo(admin_url, dbname=database_name)
    with psycopg.connect(admin_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name))
        )
    return database_url


def seed_randomized_data(database_url: str) -> dict[str, int]:
    from backend.database import initialize, open_pool
    from backend.stock import stock_for_event

    pool = open_pool(database_url, min_size=1, max_size=4)
    try:
        initialize(pool)
        event_id = str(uuid.uuid4())
        locations = ["MAIN"] + [f"STAND-{number:02d}" for number in range(1, LOCATION_COUNT)]
        products = [f"SKU-{number:03d}" for number in range(1, PRODUCT_COUNT + 1)]
        balances = {
            (location_id, sku): OPENING_QUANTITY
            for location_id in locations
            for sku in products
        }
        rng = random.Random(secrets.randbits(64))
        now = datetime.now(timezone.utc)
        movements = []
        sales = []
        requests = []

        with pool.connection() as connection, connection.transaction():
            connection.execute(
                "INSERT INTO app_events(event_id, name, status, low_stock_threshold, created_at) "
                "VALUES (%s, %s, 'OPEN', 5, %s)",
                (event_id, "Randomized test event", now.isoformat()),
            )
            with connection.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO app_locations(event_id, location_id, name) VALUES (%s, %s, %s)",
                    [
                        (event_id, location_id, f"Test location {index + 1}")
                        for index, location_id in enumerate(locations)
                    ],
                )
                cursor.executemany(
                    "INSERT INTO app_products(event_id, sku, name, variant) VALUES (%s, %s, %s, %s)",
                    [
                        (event_id, sku, f"Test product {sku}", "Randomized variant")
                        for sku in products
                    ],
                )
                cursor.executemany(
                    "INSERT INTO app_opening_stock(event_id, location_id, sku, quantity) "
                    "VALUES (%s, %s, %s, %s)",
                    [
                        (event_id, location_id, sku, OPENING_QUANTITY)
                        for location_id in locations
                        for sku in products
                    ],
                )

            for index in range(TRANSACTION_COUNT):
                timestamp = (now + timedelta(seconds=index)).isoformat()
                operation = rng.choice(("movement", "sale", "request"))
                sku = rng.choice(products)
                if operation == "request":
                    location_id = rng.choice(locations)
                    requests.append(
                        (
                            event_id,
                            f"REQ-{index:06d}",
                            timestamp,
                            location_id,
                            sku,
                            rng.randint(1, 10),
                            "PENDING",
                            "Randomized test request",
                        )
                    )
                    continue

                available = [
                    location_id
                    for location_id in locations
                    if balances[(location_id, sku)] > 0
                ]
                source = rng.choice(available)
                quantity = rng.randint(1, min(5, balances[(source, sku)]))
                if operation == "sale":
                    sales.append(
                        (
                            event_id,
                            str(uuid.uuid4()),
                            timestamp,
                            source,
                            sku,
                            quantity,
                            "Randomized test sale",
                        )
                    )
                    balances[(source, sku)] -= quantity
                else:
                    destination = rng.choice(
                        [location_id for location_id in locations if location_id != source]
                    )
                    movements.append(
                        (
                            event_id,
                            str(uuid.uuid4()),
                            timestamp,
                            sku,
                            source,
                            destination,
                            quantity,
                            "Randomized test transfer",
                        )
                    )
                    balances[(source, sku)] -= quantity
                    balances[(destination, sku)] += quantity

            with connection.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO app_movements(event_id, movement_id, timestamp, product_sku, "
                    "from_location, to_location, quantity, notes) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    movements,
                )
                cursor.executemany(
                    "INSERT INTO app_sales(event_id, sale_id, timestamp, location_id, product_sku, "
                    "quantity, notes) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    sales,
                )
                cursor.executemany(
                    "INSERT INTO app_requests(event_id, request_id, timestamp, requesting_location, "
                    "product_sku, quantity, status, notes) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    requests,
                )

        with pool.connection() as connection:
            location_count = connection.execute(
                "SELECT count(*) AS total FROM app_locations WHERE event_id = %s",
                (event_id,),
            ).fetchone()
            if location_count is None:
                raise RuntimeError("Could not verify seeded location count")
            transaction_count = 0
            for table in ("app_movements", "app_sales", "app_requests"):
                transaction_rows = connection.execute(
                    f"SELECT count(*) AS total FROM {table} WHERE event_id = %s",
                    (event_id,),
                ).fetchone()
                if transaction_rows is None:
                    raise RuntimeError(f"Could not verify seeded {table} count")
                transaction_count += transaction_rows["total"]
            counts = {
                "locations": location_count["total"],
                "transactions": transaction_count,
            }
            actual_stock = stock_for_event(connection, event_id)
        if counts != {"locations": LOCATION_COUNT, "transactions": TRANSACTION_COUNT}:
            raise RuntimeError(f"Seed verification failed: {counts}")
        for (location_id, sku), expected_quantity in balances.items():
            actual_quantity = actual_stock.get(location_id, {}).get(sku, 0)
            if actual_quantity != expected_quantity:
                raise RuntimeError(
                    f"Ledger verification failed at {location_id}/{sku}: "
                    f"expected {expected_quantity}, found {actual_quantity}"
                )
        return counts
    finally:
        pool.close()


def run_command(command: list[str], cwd: Path, env: dict[str, str]) -> int:
    print(f"\n> {' '.join(command)}", flush=True)
    return subprocess.run(command, cwd=cwd, env=env, check=False).returncode


def main() -> int:
    admin_url = os.getenv("STOCKROOM_TEST_ADMIN_URL", "").strip()
    if not admin_url:
        print(
            "Set STOCKROOM_TEST_ADMIN_URL to a PostgreSQL connection URL for a role "
            "that can create and drop databases (see the test instructions in README.md).",
            file=sys.stderr,
        )
        return 2

    admin_database = conninfo_to_dict(admin_url).get("dbname", "")
    if not admin_database:
        print("STOCKROOM_TEST_ADMIN_URL must include a database name, such as /postgres.", file=sys.stderr)
        return 2

    database_name = f"stockroom_{uuid.uuid4().hex}_test"
    database_url = ""
    created = False
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        database_url = create_database(admin_url, database_name)
        created = True

        env = os.environ.copy()
        env["DATABASE_URL"] = database_url
        env["STOCKROOM_TEST_DATABASE_URL"] = database_url
        env["STOCKROOM_DB_POOL_MIN"] = "1"
        env["STOCKROOM_DB_POOL_MAX"] = "25"

        backend_status = run_command(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-t",
                ".",
                "-p",
                "test*.py",
                "-v",
            ],
            ROOT,
            env,
        )
        npm = "npm.cmd" if os.name == "nt" else "npm"
        frontend_status = run_command([npm, "test"], ROOT / "frontend", env)
        counts = seed_randomized_data(database_url)
        print(
            f"Created disposable database {database_name}: "
            f"{counts['transactions']} transactions across {counts['locations']} locations.",
            flush=True,
        )
        return 1 if backend_status or frontend_status else 0
    except (psycopg.Error, OSError, RuntimeError, ValueError) as error:
        print(f"Test runner failed: {error}", file=sys.stderr)
        return 1
    finally:
        if created:
            with psycopg.connect(admin_url, autocommit=True) as connection:
                connection.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()",
                    (database_name,),
                )
                connection.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database_name))
                )
            print(f"Dropped disposable database {database_name}.", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
