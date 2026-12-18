"""Seed helpers used to populate demonstration stockroom data."""

from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Any

from psycopg import Connection as PsycopgConnection

from backend.core.database import transaction
from backend.services.ledger import require_event


def seed_demo_event(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> None:
    timestamp = datetime(2026, 9, 30, tzinfo=timezone.utc).isoformat()
    products = [
        ("TSHIRT-BLK-L", "Tour T-shirt", "Black / Large"),
        ("HOODIE-GRN-M", "Tour hoodie", "Forest / Medium"),
        ("CAP-LOGO-OS", "Embroidered cap", "Charcoal / One size"),
    ]
    locations = [
        ("MAIN", "Main stock"),
        ("STAND1", "North stand"),
        ("STAND2", "South stand"),
        ("VIP", "VIP suite"),
    ]
    movements = [
        ("TSHIRT-BLK-L", "MAIN", "STAND1", 25, "Opening allocation"),
        ("TSHIRT-BLK-L", "MAIN", "STAND2", 18, "Opening allocation"),
        ("HOODIE-GRN-M", "MAIN", "STAND1", 10, "Opening allocation"),
        ("CAP-LOGO-OS", "MAIN", "VIP", 8, "Suite stock"),
        ("CAP-LOGO-OS", "MAIN", "VIP", 4, "Fulfilled request"),
        ("TSHIRT-BLK-L", "STAND2", "STAND1", 5, "Stand running low"),
    ]
    sales = [
        ("STAND1", "TSHIRT-BLK-L", 6),
        ("STAND2", "TSHIRT-BLK-L", 4),
        ("STAND1", "HOODIE-GRN-M", 2),
        ("VIP", "CAP-LOGO-OS", 3),
    ]
    requests = [
        ("STAND1", "TSHIRT-BLK-L", 12, "PENDING", "Low stand stock", None),
        ("STAND2", "HOODIE-GRN-M", 6, "PENDING", "Popular size", None),
        ("VIP", "CAP-LOGO-OS", 4, "FULFILLED", "Suite top-up", "MAIN"),
    ]

    with transaction(connection):
        require_event(connection, event_id)
        has_data = connection.execute(
            "SELECT 1 FROM app_products WHERE event_id = %s "
            "UNION ALL SELECT 1 FROM app_locations WHERE event_id = %s LIMIT 1",
            (event_id, event_id),
        ).fetchone()
        if has_data:
            raise RuntimeError("Refusing to seed mock data: the event is not empty.")
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO app_products(event_id, sku, name, variant) "
                "VALUES (%s, %s, %s, %s)",
                [(event_id, *product) for product in products],
            )
            cursor.executemany(
                "INSERT INTO app_locations(event_id, location_id, name) "
                "VALUES (%s, %s, %s)",
                [(event_id, *location) for location in locations],
            )
            cursor.executemany(
                "INSERT INTO app_opening_stock(event_id, location_id, sku, quantity) "
                "VALUES (%s, 'MAIN', %s, %s)",
                [
                    (event_id, "TSHIRT-BLK-L", 80),
                    (event_id, "HOODIE-GRN-M", 50),
                    (event_id, "CAP-LOGO-OS", 20),
                ],
            )
            cursor.executemany(
                "INSERT INTO app_movements(event_id, movement_id, timestamp, product_sku, "
                "from_location, to_location, quantity, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (event_id, str(uuid.uuid4()), timestamp, *movement)
                    for movement in movements
                ],
            )
            cursor.executemany(
                "INSERT INTO app_sales(event_id, sale_id, timestamp, location_id, "
                "product_sku, quantity) VALUES (%s, %s, %s, %s, %s, %s)",
                [
                    (event_id, str(uuid.uuid4()), timestamp, *sale)
                    for sale in sales
                ],
            )
            cursor.executemany(
                "INSERT INTO app_requests(event_id, request_id, timestamp, requesting_location, "
                "product_sku, quantity, status, notes, fulfilled_from) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (event_id, f"DEMO-{index}", timestamp, *request)
                    for index, request in enumerate(requests, start=1)
                ],
            )
