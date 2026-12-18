"""Snapshot builder that compiles the stockroom state for the dashboard."""

from __future__ import annotations
from typing import Any

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection

from backend.services.ledger import require_event, stock_for_event


def build_snapshot(
    connection: PsycopgConnection[dict[str, Any]],
    event_id: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    if "VIEW_EVENTS" not in set(user.get("permissions", [])):
        raise HTTPException(status_code=403, detail="Event access is not allowed")
    event = require_event(connection, event_id)
    products = [
        dict(row)
        for row in connection.execute(
            "SELECT sku, name, variant, description, barcode FROM app_products "
            "WHERE event_id = %s ORDER BY name, variant",
            (event_id,),
        )
    ]
    locations = [
        dict(row)
        for row in connection.execute(
            "SELECT location_id, name FROM app_locations WHERE event_id = %s ORDER BY location_id",
            (event_id,),
        )
    ]
    openings = [
        dict(row)
        for row in connection.execute(
            "SELECT location_id, sku, quantity FROM app_opening_stock WHERE event_id = %s",
            (event_id,),
        )
    ]
    movements = [
        dict(row)
        for row in connection.execute(
            "SELECT m.movement_id, m.timestamp, m.product_sku AS sku, m.from_location, m.to_location, "
            "m.quantity, m.notes, u.username AS created_by FROM app_movements m "
            "LEFT JOIN app_users u ON u.user_id = m.created_by "
            "WHERE m.event_id = %s ORDER BY m.timestamp DESC, m.movement_id DESC",
            (event_id,),
        )
    ]
    sales = [
        dict(row)
        for row in connection.execute(
            "SELECT s.sale_id, s.timestamp, s.location_id, s.product_sku AS sku, s.quantity, s.notes, "
            "u.username AS created_by FROM app_sales s LEFT JOIN app_users u ON u.user_id = s.created_by "
            "WHERE s.event_id = %s ORDER BY s.timestamp DESC, s.sale_id DESC",
            (event_id,),
        )
    ]
    requests = [
        dict(row)
        for row in connection.execute(
            "SELECT r.request_id, r.timestamp, r.requesting_location, r.product_sku AS sku, r.quantity, r.status, "
            "r.notes, r.fulfilled_from, creator.username AS created_by, fulfiller.username AS fulfilled_by "
            "FROM app_requests r LEFT JOIN app_users creator ON creator.user_id = r.created_by "
            "LEFT JOIN app_users fulfiller ON fulfiller.user_id = r.fulfilled_by "
            "WHERE r.event_id = %s ORDER BY r.timestamp DESC, r.request_id DESC",
            (event_id,),
        )
    ]
    ledger_stock = stock_for_event(connection, event_id)
    stock = {
        location["location_id"]: {
            product["sku"]: ledger_stock.get(location["location_id"], {}).get(product["sku"], 0)
            for product in products
        }
        for location in locations
    }
    permissions = set(user.get("permissions", []))
    notifications = [] if not {
        "VIEW_NOTIFICATIONS",
        "RECEIVE_NOTIFICATIONS",
    } <= permissions else [
        dict(row)
        for row in connection.execute(
            "SELECT n.notification_id, n.kind, n.message, n.created_at, r.read_at "
            "FROM app_notifications n LEFT JOIN app_notification_reads r "
            "ON r.notification_id = n.notification_id AND r.user_id = %s "
            "WHERE n.event_id = %s AND (n.target_team_id IS NULL OR n.target_team_id = %s) "
            "ORDER BY n.created_at DESC LIMIT 100",
            (user["user_id"], event_id, user.get("team_id")),
        )
    ]
    history = [
        dict(row)
        for row in connection.execute(
            "SELECT h.action, h.created_at, u.username AS actor "
            "FROM app_event_history h JOIN app_users u ON u.user_id = h.actor_id "
            "WHERE h.event_id = %s ORDER BY h.created_at DESC",
            (event_id,),
        )
    ]
    counts = [
        dict(row)
        for row in connection.execute(
            "SELECT c.count_id, c.location_id, c.product_sku AS sku, c.expected_quantity, c.physical_quantity, "
            "c.variance, c.timestamp, c.notes, u.username AS created_by FROM app_closing_counts c "
            "LEFT JOIN app_users u ON u.user_id = c.created_by "
            "WHERE c.event_id = %s ORDER BY c.timestamp DESC",
            (event_id,),
        )
    ]
    warnings = [
        {"location_id": location_id, "sku": sku, "quantity": quantity}
        for location_id, product_stocks in stock.items()
        for sku, quantity in product_stocks.items()
        if quantity <= event["low_stock_threshold"]
    ]
    return {
        "event": dict(event),
        "products": products,
        "locations": locations,
        "opening_stock": openings,
        "movements": movements,
        "sales": sales,
        "requests": requests,
        "stock": stock,
        "notifications": notifications,
        "event_history": history,
        "closing_counts": counts,
        "low_stock": warnings,
        "current_user": user,
    }
