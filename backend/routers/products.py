"""Product catalogue endpoints for create, update, and CSV import actions."""

from __future__ import annotations
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from backend.core.security import StockManager, require_stock_manager
from backend.dependencies import Connection
from backend.schemas import ProductInput, ProductUpdate
from backend.services import products as product_service

router = APIRouter()


@router.post("/api/events/{event_id}/products", status_code=201)
def add_product(event_id: str, payload: ProductInput, connection: Connection, user: StockManager):
    return product_service.add_product(connection, event_id, payload, user)


@router.patch(
    "/api/events/{event_id}/products/{sku}", dependencies=[Depends(require_stock_manager)]
)
def update_product(event_id: str, sku: str, payload: ProductUpdate, connection: Connection):
    return product_service.update_product(connection, event_id, sku, payload)


@router.post("/api/events/{event_id}/products/import")
def import_products(
    event_id: str,
    csv_text: Annotated[str, Body(media_type="text/csv")],
    connection: Connection,
    user: StockManager,
):
    return product_service.import_products(connection, event_id, csv_text, user)
