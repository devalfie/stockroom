"""Event business logic for creating, closing, and snapshotting inventory runs."""

from __future__ import annotations
import uuid
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection

from backend.core.database import transaction
from backend.schemas import (
    EventInput,
    EventNotificationTeamInput,
    EventStatusInput,
    ThresholdInput,
)
from backend.services.ledger import require_event, require_open_event, utc_now


def setup_status(connection: PsycopgConnection[dict[str, Any]]) -> dict[str, bool]:
    users = connection.execute("SELECT 1 FROM app_users LIMIT 1").fetchone() is not None
    return {
        "needs_admin": not users,
        "needs_event": connection.execute("SELECT 1 FROM app_events LIMIT 1").fetchone() is None,
    }


def list_events(connection: PsycopgConnection[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in connection.execute(
            "SELECT event_id, name, status, low_stock_threshold, notification_team_id, "
            "archived_at, created_at FROM app_events ORDER BY created_at DESC"
        )
    ]


def load_cli_event_state(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, Any]:
    event = require_event(connection, event_id)
    return {
        "event": event,
        "products": list(connection.execute(
            "SELECT sku, name, variant, description FROM app_products WHERE event_id = %s",
            (event_id,),
        )),
        "locations": list(connection.execute(
            "SELECT location_id, name FROM app_locations WHERE event_id = %s",
            (event_id,),
        )),
        "opening_stock": list(connection.execute(
            "SELECT location_id, sku, quantity FROM app_opening_stock WHERE event_id = %s",
            (event_id,),
        )),
        "movements": list(connection.execute(
            "SELECT movement_id, timestamp, product_sku, from_location, to_location, quantity, notes "
            "FROM app_movements WHERE event_id = %s ORDER BY timestamp, movement_id",
            (event_id,),
        )),
        "sales": list(connection.execute(
            "SELECT sale_id, timestamp, location_id, product_sku, quantity, notes "
            "FROM app_sales WHERE event_id = %s ORDER BY timestamp, sale_id",
            (event_id,),
        )),
        "requests": list(connection.execute(
            "SELECT request_id, timestamp, requesting_location, product_sku, quantity, "
            "status, notes, fulfilled_from FROM app_requests WHERE event_id = %s "
            "ORDER BY timestamp, request_id",
            (event_id,),
        )),
    }


def create_event(
    connection: PsycopgConnection[dict[str, Any]],
    payload: EventInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Event name is required")
    event_id = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO app_events(event_id, name, status, low_stock_threshold, created_at, created_by) "
        "VALUES (%s, %s, 'OPEN', 5, %s, %s)",
        (event_id, payload.name.strip(), utc_now(), user["user_id"]),
    )
    return {
        "event_id": event_id,
        "name": payload.name.strip(),
        "status": "OPEN",
        "low_stock_threshold": 5,
        "notification_team_id": None,
        "archived_at": None,
    }


def set_threshold(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: ThresholdInput,
) -> dict[str, int]:
    require_open_event(connection, event_id)
    with transaction(connection):
        event = connection.execute(
            "SELECT event_id FROM app_events WHERE event_id = %s FOR UPDATE",
            (event_id,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        require_open_event(connection, event_id)
        connection.execute(
            "UPDATE app_events SET low_stock_threshold = %s WHERE event_id = %s",
            (payload.quantity, event_id),
        )
    return {"low_stock_threshold": payload.quantity}


def set_notification_team(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: EventNotificationTeamInput,
) -> dict[str, Any]:
    with transaction(connection):
        event = connection.execute(
            "SELECT event_id FROM app_events WHERE event_id = %s FOR UPDATE",
            (event_id,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        require_open_event(connection, event_id)
        if payload.team_id is not None:
            team = connection.execute(
                "SELECT 1 FROM app_teams WHERE team_id = %s",
                (payload.team_id,),
            ).fetchone()
            if team is None:
                raise HTTPException(status_code=404, detail="Team not found")
        connection.execute(
            "UPDATE app_events SET notification_team_id = %s WHERE event_id = %s",
            (payload.team_id, event_id),
        )
    return {"event_id": event_id, "notification_team_id": payload.team_id}


def _record_lifecycle_action(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    action: str,
    user_id: str,
) -> None:
    connection.execute(
        "INSERT INTO app_event_history(history_id, event_id, action, actor_id, created_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        (str(uuid.uuid4()), event_id, action, user_id, utc_now()),
    )


def set_status(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: EventStatusInput,
    user: dict[str, Any],
) -> dict[str, str]:
    with transaction(connection):
        event = connection.execute(
            "SELECT status, archived_at FROM app_events WHERE event_id = %s FOR UPDATE",
            (event_id,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        if event["archived_at"] is not None:
            raise HTTPException(status_code=409, detail="An archived event cannot be reopened or changed")
        if event["status"] != payload.status:
            if payload.status == "CLOSED" and connection.execute(
                "SELECT 1 FROM app_requests WHERE event_id = %s AND status = 'PENDING' LIMIT 1",
                (event_id,),
            ).fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="Resolve or cancel pending stock requests before closing the event",
                )
            connection.execute(
                "UPDATE app_events SET status = %s WHERE event_id = %s",
                (payload.status, event_id),
            )
            _record_lifecycle_action(
                connection,
                event_id,
                "CLOSED" if payload.status == "CLOSED" else "REOPENED",
                user["user_id"],
            )
    return {"event_id": event_id, "status": payload.status}


def archive_event(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    with transaction(connection):
        event = connection.execute(
            "SELECT status, archived_at FROM app_events WHERE event_id = %s FOR UPDATE",
            (event_id,),
        ).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Event not found")
        if event["status"] != "CLOSED":
            raise HTTPException(status_code=409, detail="Close the event before archiving it")
        if event["archived_at"] is not None:
            raise HTTPException(status_code=409, detail="Event is already archived")
        archived_at = utc_now()
        connection.execute(
            "UPDATE app_events SET archived_at = %s WHERE event_id = %s",
            (archived_at, event_id),
        )
        _record_lifecycle_action(connection, event_id, "ARCHIVED", user["user_id"])
    return {"event_id": event_id, "archived_at": archived_at}


def mark_notification_read(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    notification_id: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    found = connection.execute(
        "SELECT target_team_id FROM app_notifications "
        "WHERE event_id = %s AND notification_id = %s",
        (event_id, notification_id),
    ).fetchone()
    if not found:
        raise HTTPException(status_code=404, detail="Notification not found")
    permissions = set(user.get("permissions", []))
    if not {"VIEW_NOTIFICATIONS", "RECEIVE_NOTIFICATIONS"} <= permissions:
        raise HTTPException(status_code=403, detail="Notification access is not allowed")
    if found["target_team_id"] is not None and found["target_team_id"] != user.get("team_id"):
        raise HTTPException(status_code=404, detail="Notification not found")
    connection.execute(
        "INSERT INTO app_notification_reads(notification_id, user_id, read_at) VALUES (%s, %s, %s) "
        "ON CONFLICT(notification_id, user_id) DO UPDATE SET read_at = excluded.read_at",
        (notification_id, user["user_id"], utc_now()),
    )
    return {"notification_id": notification_id, "read": True}
