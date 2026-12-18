"""Location management endpoints for event inventory layouts."""

from __future__ import annotations
from fastapi import APIRouter, Depends

from backend.core.security import StockManager, require_stock_manager
from backend.dependencies import Connection
from backend.schemas import LocationInput, LocationUpdate
from backend.services import locations as location_service

router = APIRouter()


@router.post("/api/events/{event_id}/locations", status_code=201)
def add_location(event_id: str, payload: LocationInput, connection: Connection, user: StockManager):
    return location_service.add_location(connection, event_id, payload, user)


@router.patch(
    "/api/events/{event_id}/locations/{location_id}",
    dependencies=[Depends(require_stock_manager)],
)
def update_location(
    event_id: str,
    location_id: str,
    payload: LocationUpdate,
    connection: Connection,
):
    return location_service.update_location(connection, event_id, location_id, payload)
