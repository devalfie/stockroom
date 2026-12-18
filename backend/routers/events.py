"""Event lifecycle routes for creation, selection, and snapshot access."""

from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException

from backend.core.database import read_transaction
from backend.core.security import (
    CurrentUser,
    Manager,
    require_manager,
)
from backend.dependencies import Connection
from backend.schemas import (
    EventInput,
    EventNotificationTeamInput,
    EventStatusInput,
    ThresholdInput,
)
from backend.services import events as event_service
from backend.services.snapshot import build_snapshot

router = APIRouter()


@router.get("/api/events")
def list_events(connection: Connection, user: CurrentUser):
    if "VIEW_EVENTS" not in set(user.get("permissions", [])):
        raise HTTPException(status_code=403, detail="Event access is not allowed")
    return event_service.list_events(connection)


@router.post("/api/events", status_code=201)
def create_event(payload: EventInput, connection: Connection, user: Manager):
    return event_service.create_event(connection, payload, user)


@router.get("/api/events/{event_id}/snapshot")
def get_snapshot(event_id: str, connection: Connection, user: CurrentUser):
    with read_transaction(connection):
        return build_snapshot(connection, event_id, user)


@router.patch(
    "/api/events/{event_id}/low-stock-threshold",
    dependencies=[Depends(require_manager)],
)
def set_threshold(event_id: str, payload: ThresholdInput, connection: Connection):
    return event_service.set_threshold(connection, event_id, payload)


@router.patch(
    "/api/events/{event_id}/status",
    dependencies=[Depends(require_manager)],
)
def set_status(
    event_id: str,
    payload: EventStatusInput,
    connection: Connection,
    user: Manager,
):
    return event_service.set_status(connection, event_id, payload, user)


@router.patch(
    "/api/events/{event_id}/notification-team",
    dependencies=[Depends(require_manager)],
)
def set_notification_team(
    event_id: str, payload: EventNotificationTeamInput, connection: Connection
):
    return event_service.set_notification_team(connection, event_id, payload)


@router.post(
    "/api/events/{event_id}/archive",
    dependencies=[Depends(require_manager)],
)
def archive_event(event_id: str, connection: Connection, user: Manager):
    return event_service.archive_event(connection, event_id, user)


@router.post("/api/events/{event_id}/notifications/{notification_id}/read")
def mark_notification_read(
    event_id: str, notification_id: str, connection: Connection, user: CurrentUser
):
    return event_service.mark_notification_read(
        connection, event_id, notification_id, user
    )
