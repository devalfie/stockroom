"""Shared stock-ledger queries and row-level locking helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def clean_code(value: str | None) -> str:
    if value is None:
        return ""
    return str(value).strip().upper()


def require_event(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, Any]:
    event = connection.execute(
        "SELECT * FROM app_events WHERE event_id = %s", (event_id,)
    ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


def require_open_event(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, Any]:
    event = require_event(connection, event_id)
    if event["status"] != "OPEN":
        raise HTTPException(
            status_code=409,
            detail="Event is closed; reopen it before recording new stock activity",
        )
    return event


def require_open_event(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, Any]:
    event = require_event(connection, event_id)
    if event["archived_at"] is not None:
        raise HTTPException(status_code=409, detail="Event is archived and read-only")
    if event["status"] != "OPEN":
        raise HTTPException(
            status_code=409,
            detail="Event is closed; reopen it before making this change",
        )
    return event


def require_product(
    connection: PsycopgConnection[dict[str, Any]], event_id: str, sku: str
) -> dict[str, Any]:
    product = connection.execute(
        "SELECT * FROM app_products WHERE event_id = %s AND sku = %s",
        (event_id, clean_code(sku)),
    ).fetchone()
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product {sku} not found")
    return product


def require_location(
    connection: PsycopgConnection[dict[str, Any]], event_id: str, location_id: str
) -> dict[str, Any]:
    location_id = clean_code(location_id)
    location = connection.execute(
        "SELECT * FROM app_locations WHERE event_id = %s AND location_id = %s",
        (event_id, location_id),
    ).fetchone()
    if location is None:
        raise HTTPException(status_code=404, detail=f"Location {location_id} not found")
    return location


def lock_event_for_activity_write(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, Any]:
    event = connection.execute(
        "SELECT event_id, status, archived_at, notification_team_id "
        "FROM app_events WHERE event_id = %s FOR UPDATE",
        (event_id,),
    ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if event["archived_at"] is not None:
        raise HTTPException(status_code=409, detail="Event is archived and read-only")
    if event["status"] != "OPEN":
        raise HTTPException(
            status_code=409,
            detail="Event is closed; reopen it before recording stock activity",
        )
    return dict(event)


def lock_product(
    connection: PsycopgConnection[dict[str, Any]], event_id: str, sku: str
) -> None:
    product = connection.execute(
        "SELECT sku FROM app_products WHERE event_id = %s AND sku = %s FOR UPDATE",
        (event_id, clean_code(sku)),
    ).fetchone()
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product {sku} not found")


def stock_at(
    connection: PsycopgConnection[dict[str, Any]], event_id: str, location_id: str, sku: str
) -> int:
    row = connection.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) AS quantity
        FROM (
            SELECT quantity
            FROM app_opening_stock
            WHERE event_id = %s AND location_id = %s AND sku = %s
            UNION ALL
            SELECT quantity
            FROM app_movements
            WHERE event_id = %s AND to_location = %s AND product_sku = %s
            UNION ALL
            SELECT -quantity
            FROM app_movements
            WHERE event_id = %s AND from_location = %s AND product_sku = %s
            UNION ALL
            SELECT -quantity
            FROM app_sales
            WHERE event_id = %s AND location_id = %s AND product_sku = %s
        ) AS ledger
        """,
        (
            event_id, location_id, sku,
            event_id, location_id, sku,
            event_id, location_id, sku,
            event_id, location_id, sku,
        ),
    ).fetchone()
    if row is None:
        raise RuntimeError("Stock balance query did not return a row")
    return row["quantity"]


def stock_for_event(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, dict[str, int]]:
    totals: dict[str, dict[str, int]] = {}
    rows = connection.execute(
        """
        SELECT location_id, sku, SUM(quantity) AS quantity
        FROM (
            SELECT location_id, sku, quantity
            FROM app_opening_stock
            WHERE event_id = %s
            UNION ALL
            SELECT to_location AS location_id, product_sku AS sku, quantity
            FROM app_movements
            WHERE event_id = %s
            UNION ALL
            SELECT from_location AS location_id, product_sku AS sku, -quantity AS quantity
            FROM app_movements
            WHERE event_id = %s
            UNION ALL
            SELECT location_id, product_sku AS sku, -quantity AS quantity
            FROM app_sales
            WHERE event_id = %s
        ) AS ledger
        GROUP BY location_id, sku
        """,
        (event_id, event_id, event_id, event_id),
    )
    for row in rows:
        totals.setdefault(row["location_id"], {})[row["sku"]] = row["quantity"]
    return totals


def event_activity_exists(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> bool:
    row = connection.execute(
        """
        SELECT
            EXISTS (
                SELECT 1 FROM app_movements WHERE event_id = %s
            ) OR EXISTS (
                SELECT 1 FROM app_sales WHERE event_id = %s
            ) OR EXISTS (
                SELECT 1 FROM app_requests WHERE event_id = %s
            ) AS has_activity
        """,
        (event_id, event_id, event_id),
    ).fetchone()
    if row is None:
        raise RuntimeError("Event activity query did not return a row")
    return row["has_activity"]
