"""Inventory movement services for transfers, sales, and low-stock checks."""

from __future__ import annotations
import uuid
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection

from backend.core.database import transaction
from backend.schemas import ClosingCountInput, MovementInput, OpeningStockInput, SaleInput
from backend.services.ledger import (
    clean_code,
    event_activity_exists,
    lock_event_for_activity_write,
    lock_product,
    require_event,
    require_location,
    require_open_event,
    require_product,
    stock_at,
    utc_now,
)


def set_opening_stock(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: OpeningStockInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    location_id = clean_code(payload.location_id)
    sku = clean_code(payload.sku)
    require_location(connection, event_id, location_id)
    require_product(connection, event_id, sku)
    if event_activity_exists(connection, event_id):
        raise HTTPException(status_code=409, detail="Opening stock is locked after event activity begins")
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        lock_product(connection, event_id, sku)
        if event_activity_exists(connection, event_id):
            raise HTTPException(status_code=409, detail="Opening stock is locked after event activity begins")
        connection.execute(
            "INSERT INTO app_opening_stock(event_id, location_id, sku, quantity, created_by) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT(event_id, location_id, sku) "
            "DO UPDATE SET quantity = excluded.quantity, created_by = excluded.created_by",
            (event_id, location_id, sku, payload.quantity, user["user_id"]),
        )
    return {"location_id": location_id, "sku": sku, "quantity": payload.quantity}


def record_movement(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: MovementInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    source = clean_code(payload.from_location)
    destination = clean_code(payload.to_location)
    sku = clean_code(payload.sku)
    require_location(connection, event_id, source)
    require_location(connection, event_id, destination)
    require_product(connection, event_id, sku)
    if source == destination:
        raise HTTPException(status_code=422, detail="A location cannot transfer stock to itself")
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        lock_product(connection, event_id, sku)
        available = stock_at(connection, event_id, source, sku)
        if available < payload.quantity:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock at {source}: {available} available, {payload.quantity} requested",
            )
        movement_id = str(uuid.uuid4())
        timestamp = utc_now()
        notes = payload.notes.strip()
        connection.execute(
            "INSERT INTO app_movements VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                event_id, movement_id, timestamp, sku, source, destination, payload.quantity,
                notes, user["user_id"],
            ),
        )
    return {
        "movement_id": movement_id, "timestamp": timestamp, "sku": sku, "from_location": source,
        "to_location": destination, "quantity": payload.quantity, "notes": notes,
        "created_by": user["user_id"],
    }


def record_sale(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: SaleInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    location_id = clean_code(payload.location_id)
    sku = clean_code(payload.sku)
    require_location(connection, event_id, location_id)
    require_product(connection, event_id, sku)
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        lock_product(connection, event_id, sku)
        available = stock_at(connection, event_id, location_id, sku)
        if available < payload.quantity:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock at {location_id}: {available} available, {payload.quantity} requested",
            )
        sale_id = str(uuid.uuid4())
        timestamp = utc_now()
        notes = payload.notes.strip()
        connection.execute(
            "INSERT INTO app_sales VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (event_id, sale_id, timestamp, location_id, sku, payload.quantity, notes, user["user_id"]),
        )
    return {
        "sale_id": sale_id, "timestamp": timestamp, "location_id": location_id, "sku": sku,
        "quantity": payload.quantity, "notes": notes, "created_by": user["user_id"],
    }


def record_closing_count(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: ClosingCountInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_event(connection, event_id)
    location_id = clean_code(payload.location_id)
    sku = clean_code(payload.sku)
    require_location(connection, event_id, location_id)
    require_product(connection, event_id, sku)
    count_id = str(uuid.uuid4())
    timestamp = utc_now()
    with transaction(connection):
        event = connection.execute(
            "SELECT archived_at FROM app_events WHERE event_id = %s FOR UPDATE",
            (event_id,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        if event["archived_at"] is not None:
            raise HTTPException(status_code=409, detail="Event is archived and read-only")
        lock_product(connection, event_id, sku)
        expected = stock_at(connection, event_id, location_id, sku)
        variance = payload.physical_quantity - expected
        connection.execute(
            "INSERT INTO app_closing_counts VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                count_id, event_id, location_id, sku, expected, payload.physical_quantity,
                variance, timestamp, payload.notes.strip(), user["user_id"],
            ),
        )
    return {
        "count_id": count_id, "location_id": location_id, "sku": sku,
        "expected_quantity": expected, "physical_quantity": payload.physical_quantity,
        "variance": variance, "timestamp": timestamp, "created_by": user["user_id"],
    }
