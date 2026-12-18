"""Location service logic for adding and managing inventory sites."""

from __future__ import annotations
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection
from psycopg.errors import UniqueViolation

from backend.core.database import transaction
from backend.schemas import LocationInput, LocationUpdate
from backend.services.ledger import (
    clean_code,
    lock_event_for_activity_write,
    require_location,
)


def add_location(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: LocationInput,
    user: dict[str, Any],
) -> dict[str, str]:
    location_id = clean_code(payload.location_id)
    if not location_id or not payload.name.strip():
        raise HTTPException(status_code=422, detail="Location code and name are required")
    try:
        with transaction(connection):
            lock_event_for_activity_write(connection, event_id)
            connection.execute(
                "INSERT INTO app_locations(event_id, location_id, name, created_by) VALUES (%s, %s, %s, %s)",
                (event_id, location_id, payload.name.strip(), user["user_id"]),
            )
    except UniqueViolation as error:
        raise HTTPException(status_code=409, detail="Location ID already exists in this event") from error
    return {"location_id": location_id, "name": payload.name.strip()}


def update_location(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    location_id: str,
    payload: LocationUpdate,
) -> dict[str, str]:
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Location name is required")
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        require_location(connection, event_id, location_id)
        connection.execute(
            "UPDATE app_locations SET name = %s WHERE event_id = %s AND location_id = %s",
            (payload.name.strip(), event_id, clean_code(location_id)),
        )
    return {"location_id": clean_code(location_id), "name": payload.name.strip()}
