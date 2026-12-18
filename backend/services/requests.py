"""Request fulfillment service logic for stock allocation workflows."""

from __future__ import annotations
import uuid
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection

from backend.core.database import transaction
from backend.schemas import FulfillInput, RequestInput
from backend.services.ledger import (
    clean_code,
    lock_event_for_activity_write,
    lock_product,
    require_location,
    require_open_event,
    require_product,
    stock_at,
    utc_now,
)


def raise_request(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: RequestInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    location_id = clean_code(payload.location_id)
    sku = clean_code(payload.sku)
    require_location(connection, event_id, location_id)
    require_product(connection, event_id, sku)
    request_id = f"REQ-{uuid.uuid4().hex[:10].upper()}"
    timestamp = utc_now()
    notes = payload.notes.strip()
    with transaction(connection):
        locked_event = lock_event_for_activity_write(connection, event_id)
        connection.execute(
            "INSERT INTO app_requests(event_id, request_id, timestamp, requesting_location, product_sku, quantity, "
            "status, notes, created_by) VALUES (%s, %s, %s, %s, %s, %s, 'PENDING', %s, %s)",
            (event_id, request_id, timestamp, location_id, sku, payload.quantity, notes, user["user_id"]),
        )
        connection.execute(
            "INSERT INTO app_notifications(notification_id, event_id, kind, message, target_team_id, "
            "created_at, created_by) VALUES (%s, %s, 'STOCK_REQUEST', %s, %s, %s, %s)",
            (
                str(uuid.uuid4()), event_id,
                f"{location_id} requested {payload.quantity} × {sku}",
                locked_event["notification_team_id"], timestamp, user["user_id"],
            ),
        )
    return {
        "request_id": request_id, "timestamp": timestamp, "requesting_location": location_id,
        "sku": sku, "quantity": payload.quantity, "status": "PENDING", "notes": notes,
        "created_by": user["user_id"],
    }


def fulfill_request(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    request_id: str,
    payload: FulfillInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    supplying = clean_code(payload.supplying_location)
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        request_row = connection.execute(
            "SELECT * FROM app_requests WHERE event_id = %s AND request_id = %s FOR UPDATE",
            (event_id, request_id),
        ).fetchone()
        if request_row is None:
            raise HTTPException(status_code=404, detail="Stock request not found")
        if request_row["status"] != "PENDING":
            raise HTTPException(status_code=409, detail=f"Request is already {request_row['status'].lower()}")
        require_location(connection, event_id, supplying)
        if supplying == request_row["requesting_location"]:
            raise HTTPException(status_code=422, detail="A location cannot supply itself")
        lock_product(connection, event_id, request_row["product_sku"])
        available = stock_at(connection, event_id, supplying, request_row["product_sku"])
        if available < request_row["quantity"]:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock at {supplying}: {available} available, {request_row['quantity']} requested",
            )
        timestamp = utc_now()
        movement_id = str(uuid.uuid4())
        connection.execute(
            "INSERT INTO app_movements VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                event_id, movement_id, timestamp, request_row["product_sku"], supplying,
                request_row["requesting_location"], request_row["quantity"],
                f"Fulfilled {request_id}", user["user_id"],
            ),
        )
        connection.execute(
            "UPDATE app_requests SET status = 'FULFILLED', fulfilled_from = %s, fulfilled_by = %s "
            "WHERE event_id = %s AND request_id = %s AND status = 'PENDING'",
            (supplying, user["user_id"], event_id, request_id),
        )
    return {"request_id": request_id, "movement_id": movement_id, "status": "FULFILLED"}


def cancel_request(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    request_id: str,
) -> dict[str, str]:
    require_open_event(connection, event_id)
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        request_row = connection.execute(
            "SELECT request_id FROM app_requests WHERE event_id = %s AND request_id = %s FOR UPDATE",
            (event_id, request_id),
        ).fetchone()
        if request_row is None:
            raise HTTPException(status_code=404, detail="Stock request not found")
        cursor = connection.execute(
            "UPDATE app_requests SET status = 'CANCELLED' "
            "WHERE event_id = %s AND request_id = %s AND status = 'PENDING'",
            (event_id, request_id),
        )
    if cursor.rowcount != 1:
        raise HTTPException(status_code=409, detail="Only a pending request can be cancelled")
    return {"request_id": request_id, "status": "CANCELLED"}
