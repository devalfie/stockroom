"""Movement and inventory management endpoints for stock adjustments."""

from __future__ import annotations
from fastapi import APIRouter

from backend.core.security import ActivityUser, StockManager
from backend.dependencies import Connection
from backend.schemas import ClosingCountInput, MovementInput, OpeningStockInput, SaleInput
from backend.services import stock as stock_service

router = APIRouter()


@router.put("/api/events/{event_id}/opening-stock")
def set_opening_stock(
    event_id: str, payload: OpeningStockInput, connection: Connection, user: StockManager
):
    return stock_service.set_opening_stock(connection, event_id, payload, user)


@router.post("/api/events/{event_id}/movements", status_code=201)
def record_movement(
    event_id: str, payload: MovementInput, connection: Connection, user: ActivityUser
):
    return stock_service.record_movement(connection, event_id, payload, user)


@router.post("/api/events/{event_id}/sales", status_code=201)
def record_sale(event_id: str, payload: SaleInput, connection: Connection, user: ActivityUser):
    return stock_service.record_sale(connection, event_id, payload, user)


@router.post("/api/events/{event_id}/closing-counts", status_code=201)
def record_closing_count(
    event_id: str,
    payload: ClosingCountInput,
    connection: Connection,
    user: StockManager,
):
    return stock_service.record_closing_count(connection, event_id, payload, user)
