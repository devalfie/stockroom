from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from backend.core.database import DatabasePool, initialize, open_pool
from backend.schemas import (
    FulfillInput,
    LocationInput,
    MovementInput,
    OpeningStockInput,
    ProductInput,
    RequestInput,
    SaleInput,
)
from backend.services import events as event_service
from backend.services import locations as location_service
from backend.services import products as product_service
from backend.services import requests as request_service
from backend.services import stock as stock_service
from backend.services.ledger import clean_code, stock_at
from backend.services.reporting import build_report_csv


def normalize_optional_text(value: str | None) -> str:
    return "" if value is None else str(value).strip()


@dataclass
class Product:
    sku: str
    name: str
    variant: str
    description: str = ""


@dataclass
class Location:
    location_id: str
    name: str


@dataclass
class StockMovement:
    movement_id: str
    timestamp: str
    product_sku: str
    from_location: str
    to_location: str
    quantity: int
    notes: str = ""


@dataclass
class Sale:
    sale_id: str
    timestamp: str
    location_id: str
    product_sku: str
    quantity: int
    notes: str = ""


@dataclass
class StockRequest:
    request_id: str
    timestamp: str
    requesting_location: str
    product_sku: str
    quantity: int
    status: str = "PENDING"
    notes: str = ""
    fulfilled_from: str = ""


class MerchandiseSystem:
    def __init__(
        self,
        event_id: str,
        pool: DatabasePool | None = None,
    ):
        self.pool = pool or open_pool()
        self.owns_pool = pool is None
        initialize(self.pool)
        self.event_id = event_id
        self.products: dict[str, Product] = {}
        self.locations: dict[str, Location] = {}
        self.opening_stock: dict[str, dict[str, int]] = {}
        self.movements: list[StockMovement] = []
        self.sales: list[Sale] = []
        self.requests: list[StockRequest] = []
        self.load()

    def load(self) -> None:
        with self.pool.connection() as connection:
            state = event_service.load_cli_event_state(connection, self.event_id)
            event = state["event"]
            self.event_name = event["name"]
            self.products = {
                row["sku"]: Product(
                    row["sku"], row["name"], row["variant"], row["description"]
                )
                for row in state["products"]
            }
            self.locations = {
                row["location_id"]: Location(row["location_id"], row["name"])
                for row in state["locations"]
            }
            self.opening_stock = {}
            for row in state["opening_stock"]:
                self.opening_stock.setdefault(row["location_id"], {})[row["sku"]] = row["quantity"]
            self.movements = [
                StockMovement(
                    row["movement_id"], row["timestamp"], row["product_sku"],
                    row["from_location"], row["to_location"], row["quantity"], row["notes"],
                )
                for row in state["movements"]
            ]
            self.sales = [
                Sale(
                    row["sale_id"], row["timestamp"], row["location_id"],
                    row["product_sku"], row["quantity"], row["notes"],
                )
                for row in state["sales"]
            ]
            self.requests = [
                StockRequest(
                    row["request_id"], row["timestamp"], row["requesting_location"],
                    row["product_sku"], row["quantity"], row["status"], row["notes"],
                    row["fulfilled_from"] or "",
                )
                for row in state["requests"]
            ]

    def close(self) -> None:
        if self.owns_pool:
            self.pool.close()

    def add_product(self, sku: str, name: str, variant: str, description: str = "") -> Product:
        sku = clean_code(sku)
        name = normalize_optional_text(name)
        variant = normalize_optional_text(variant)
        description = normalize_optional_text(description)
        if not sku or not name or not variant:
            raise ValueError("SKU, Name, and Variant are required.")
        payload = ProductInput(sku=sku, name=name, variant=variant, description=description)
        try:
            with self.pool.connection() as connection:
                product_service.add_product(connection, self.event_id, payload, {"user_id": None})
        except HTTPException as error:
            if error.status_code == 409:
                raise ValueError(f"Product SKU '{sku}' already exists.") from error
            raise
        self.load()
        return self.products[sku]

    def add_location(self, location_id: str, name: str) -> Location:
        location_id = clean_code(location_id)
        name = normalize_optional_text(name)
        if not location_id or not name:
            raise ValueError("Location ID and Name are required.")
        payload = LocationInput(location_id=location_id, name=name)
        try:
            with self.pool.connection() as connection:
                location_service.add_location(connection, self.event_id, payload, {"user_id": None})
        except HTTPException as error:
            if error.status_code == 409:
                raise ValueError(f"Location ID '{location_id}' already exists.") from error
            raise
        self.load()
        return self.locations[location_id]

    def set_opening_stock(self, location_id: str, sku: str, quantity: int) -> None:
        location_id, sku = clean_code(location_id), clean_code(sku)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 0:
            raise ValueError("Opening stock must be a non-negative whole number.")
        payload = OpeningStockInput(location_id=location_id, sku=sku, quantity=quantity)
        try:
            with self.pool.connection() as connection:
                stock_service.set_opening_stock(connection, self.event_id, payload, {"user_id": None})
        except HTTPException as error:
            if error.status_code == 409 and error.detail == "Opening stock is locked after event activity begins":
                raise ValueError("Opening stock can only be set before event activity begins.") from error
            raise
        self.load()

    def get_calculated_stock(self, location_id: str, sku: str) -> int:
        location_id = clean_code(location_id)
        sku = clean_code(sku)
        with self.pool.connection() as connection:
            return stock_at(connection, self.event_id, location_id, sku)

    def record_movement(
        self, from_loc: str, to_loc: str, sku: str, quantity: int, notes: str = ""
    ) -> StockMovement:
        from_loc, to_loc, sku = clean_code(from_loc), clean_code(to_loc), clean_code(sku)
        notes = normalize_optional_text(notes)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")
        if from_loc == to_loc:
            raise ValueError("A location cannot transfer stock to itself.")
        payload = MovementInput(
            from_location=from_loc, to_location=to_loc, sku=sku, quantity=quantity, notes=notes
        )
        try:
            with self.pool.connection() as connection:
                result = stock_service.record_movement(
                    connection, self.event_id, payload, {"user_id": None}
                )
        except HTTPException as error:
            if error.status_code == 409 and isinstance(error.detail, str) and error.detail.startswith(
                f"Insufficient stock at {from_loc}: "
            ):
                available = error.detail.removeprefix(f"Insufficient stock at {from_loc}: ").split(
                    " available", 1
                )[0]
                if available.isdigit():
                    raise ValueError(
                        f"Cannot move more stock than is available at '{from_loc}'. "
                        f"Available: {available}, Requested: {quantity}."
                    ) from error
            raise
        movement = StockMovement(
            result["movement_id"], result["timestamp"], sku, from_loc, to_loc, quantity, notes
        )
        self.load()
        return movement

    def record_sale(
        self, location_id: str, sku: str, quantity: int, notes: str = ""
    ) -> Sale:
        location_id, sku = clean_code(location_id), clean_code(sku)
        notes = normalize_optional_text(notes)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Quantity sold must be greater than zero.")
        payload = SaleInput(location_id=location_id, sku=sku, quantity=quantity, notes=notes)
        try:
            with self.pool.connection() as connection:
                result = stock_service.record_sale(
                    connection, self.event_id, payload, {"user_id": None}
                )
        except HTTPException as error:
            if error.status_code == 409 and isinstance(error.detail, str) and error.detail.startswith(
                f"Insufficient stock at {location_id}: "
            ):
                available = error.detail.removeprefix(f"Insufficient stock at {location_id}: ").split(
                    " available", 1
                )[0]
                if available.isdigit():
                    raise ValueError(
                        f"Cannot record sale. Stand '{location_id}' does not have enough stock. "
                        f"Available: {available}, Sold: {quantity}."
                    ) from error
            raise
        sale = Sale(result["sale_id"], result["timestamp"], location_id, sku, quantity, notes)
        self.load()
        return sale

    def raise_request(
        self, requesting_loc: str, sku: str, quantity: int, notes: str = ""
    ) -> StockRequest:
        requesting_loc, sku = clean_code(requesting_loc), clean_code(sku)
        notes = normalize_optional_text(notes)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Request quantity must be greater than zero.")
        payload = RequestInput(location_id=requesting_loc, sku=sku, quantity=quantity, notes=notes)
        with self.pool.connection() as connection:
            result = request_service.raise_request(
                connection, self.event_id, payload, {"user_id": None}
            )
        request = StockRequest(
            result["request_id"], result["timestamp"], result["requesting_location"],
            sku, quantity, result["status"], notes,
        )
        self.load()
        return request

    def cancel_request(self, request_id: str) -> None:
        request_id = clean_code(request_id)
        try:
            with self.pool.connection() as connection:
                request_service.cancel_request(connection, self.event_id, request_id)
        except HTTPException as error:
            if error.status_code in {404, 409}:
                raise ValueError(f"Request '{request_id}' is not pending.") from error
            raise
        self.load()

    def fulfill_request(self, request_id: str, supplying_loc: str) -> StockMovement:
        request_id = clean_code(request_id)
        supplying_loc = clean_code(supplying_loc)
        try:
            with self.pool.connection() as connection:
                result = request_service.fulfill_request(
                    connection,
                    self.event_id,
                    request_id,
                    FulfillInput(supplying_location=supplying_loc),
                    {"user_id": None},
                )
        except HTTPException as error:
            if error.status_code == 404:
                raise ValueError(f"Request ID '{request_id}' not found.") from error
            if error.status_code == 409 and isinstance(error.detail, str):
                if error.detail.startswith("Request is already "):
                    status = error.detail.removeprefix("Request is already ").upper()
                    raise ValueError(f"Request '{request_id}' is already {status}.") from error
                if error.detail.startswith(f"Insufficient stock at {supplying_loc}: "):
                    stock_error = error.detail.removeprefix(
                        f"Insufficient stock at {supplying_loc}: "
                    )
                    available, requested = stock_error.split(" available, ", 1)
                    requested = requested.removesuffix(" requested")
                    if available.isdigit() and requested.isdigit():
                        raise ValueError(
                            f"Cannot move more stock than is available at '{supplying_loc}'. "
                            f"Available: {available}, Requested: {requested}."
                        ) from error
            if error.status_code == 422 and error.detail == "A location cannot supply itself":
                raise ValueError("A location cannot transfer stock to itself.") from error
            raise
        self.load()
        movement = next(
            item for item in self.movements if item.movement_id == result["movement_id"]
        )
        return movement

    def export_report_csv(self, file_path: Path = Path("event_report.csv")) -> None:
        with self.pool.connection() as connection:
            content = build_report_csv(connection, self.event_id)
        file_path.write_bytes(content)


def list_events(pool: DatabasePool) -> list[dict[str, Any]]:
    with pool.connection() as connection:
        return event_service.list_events(connection)
