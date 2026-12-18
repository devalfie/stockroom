"""Stock request endpoints for fulfillment and status tracking."""

from __future__ import annotations
from fastapi import APIRouter, Depends

from backend.core.security import ActivityUser, StockManager, require_stock_manager
from backend.dependencies import Connection
from backend.schemas import FulfillInput, RequestInput
from backend.services import requests as request_service

router = APIRouter()


@router.post("/api/events/{event_id}/requests", status_code=201)
def raise_request(event_id: str, payload: RequestInput, connection: Connection, user: ActivityUser):
    return request_service.raise_request(connection, event_id, payload, user)


@router.post("/api/events/{event_id}/requests/{request_id}/fulfill")
def fulfill_request(
    event_id: str,
    request_id: str,
    payload: FulfillInput,
    connection: Connection,
    user: StockManager,
):
    return request_service.fulfill_request(
        connection, event_id, request_id, payload, user
    )


@router.post(
    "/api/events/{event_id}/requests/{request_id}/cancel",
    dependencies=[Depends(require_stock_manager)],
)
def cancel_request(event_id: str, request_id: str, connection: Connection):
    return request_service.cancel_request(connection, event_id, request_id)
