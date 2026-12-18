"""Product service logic for catalogue validation, stock integrity, and CSV imports."""

from __future__ import annotations
import csv
import io
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection
from psycopg.errors import UniqueViolation
from pydantic import ValidationError

from backend.core.database import transaction
from backend.schemas import ProductInput, ProductUpdate
from backend.services.ledger import (
    clean_code,
    lock_event_for_activity_write,
    require_open_event,
    require_product,
)


def add_product(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    payload: ProductInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    sku = clean_code(payload.sku)
    barcode = payload.barcode.strip() or None if payload.barcode is not None else None
    if not sku or not payload.name.strip() or not payload.variant.strip():
        raise HTTPException(status_code=422, detail="SKU, product name, and variant are required")
    try:
        with transaction(connection):
            lock_event_for_activity_write(connection, event_id)
            connection.execute(
                "INSERT INTO app_products(event_id, sku, name, variant, description, barcode, created_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    event_id, sku, payload.name.strip(), payload.variant.strip(),
                    payload.description.strip(), barcode, user["user_id"],
                ),
            )
    except UniqueViolation as error:
        raise HTTPException(status_code=409, detail="SKU or barcode already exists in this event") from error
    return {"sku": sku, "name": payload.name.strip(), "variant": payload.variant.strip(), "barcode": barcode}


def update_product(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    sku: str,
    payload: ProductUpdate,
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    require_product(connection, event_id, sku)
    barcode = payload.barcode.strip() or None if payload.barcode is not None else None
    if not payload.name.strip() or not payload.variant.strip():
        raise HTTPException(status_code=422, detail="Product name and variant are required")
    try:
        with transaction(connection):
            lock_event_for_activity_write(connection, event_id)
            connection.execute(
                "UPDATE app_products SET name = %s, variant = %s, description = %s, barcode = %s "
                "WHERE event_id = %s AND sku = %s",
                (
                    payload.name.strip(), payload.variant.strip(), payload.description.strip(),
                    barcode, event_id, clean_code(sku),
                ),
            )
    except UniqueViolation as error:
        raise HTTPException(status_code=409, detail="Barcode already exists in this event") from error
    return {
        "sku": clean_code(sku), "name": payload.name.strip(), "variant": payload.variant.strip(),
        "description": payload.description.strip(), "barcode": barcode,
    }


def import_products(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    csv_text: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    require_open_event(connection, event_id)
    try:
        rows = list(csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff"))))
    except csv.Error as error:
        raise HTTPException(status_code=422, detail="Upload a valid UTF-8 CSV file") from error
    required = {"sku", "name", "variant"}
    if not rows or not required.issubset({key.strip().lower() for key in (rows[0] or {})}):
        raise HTTPException(status_code=422, detail="CSV must include SKU, name, and variant columns")
    inserted = []
    errors = []
    with transaction(connection):
        lock_event_for_activity_write(connection, event_id)
        for index, row in enumerate(rows, start=2):
            normalized = {str(key).strip().lower(): (value or "").strip() for key, value in row.items() if key}
            sku = clean_code(normalized.get("sku", ""))
            name = normalized.get("name", "")
            variant = normalized.get("variant", "")
            if not sku or not name or not variant:
                errors.append({"row": index, "error": "SKU, name, and variant are required"})
                continue
            try:
                product = ProductInput.model_validate(normalized)
            except ValidationError as error:
                invalid_fields = sorted({str(issue["loc"][0]) for issue in error.errors()})
                errors.append(
                    {"row": index, "error": f"Invalid product fields: {', '.join(invalid_fields)}"}
                )
                continue
            barcode = product.barcode.strip() or None if product.barcode is not None else None
            inserted_row = connection.execute(
                "INSERT INTO app_products(event_id, sku, name, variant, description, barcode, created_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT DO NOTHING RETURNING sku",
                (
                    event_id,
                    clean_code(product.sku),
                    product.name.strip(),
                    product.variant.strip(),
                    product.description.strip(),
                    barcode,
                    user["user_id"],
                ),
            )
            if inserted_row.fetchone():
                inserted.append(clean_code(product.sku))
            else:
                errors.append(
                    {"row": index, "error": f"SKU or barcode already exists: {clean_code(product.sku)}"}
                )
    return {"imported": inserted, "errors": errors}
