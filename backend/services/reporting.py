"""Reporting service logic for generating downloadable stock summaries."""

from __future__ import annotations
import csv
import io
from collections import defaultdict
from typing import Any
from xml.sax.saxutils import escape

from psycopg import Connection as PsycopgConnection

from backend.core.database import read_transaction
from backend.services.ledger import require_event, stock_for_event


def build_report_csv(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> bytes:
    with read_transaction(connection):
        return build_csv(build_report(connection, event_id))


def build_report_pdf(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> bytes:
    with read_transaction(connection):
        return build_pdf(build_report(connection, event_id))


def build_report(
    connection: PsycopgConnection[dict[str, Any]], event_id: str
) -> dict[str, Any]:
    event = require_event(connection, event_id)
    products = [
        dict(row)
        for row in connection.execute(
            "SELECT sku, name, variant FROM app_products WHERE event_id = %s ORDER BY sku",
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
    movement_rows = [
        dict(row)
        for row in connection.execute(
            "SELECT timestamp, 'TRANSFER' AS type, product_sku AS sku, from_location, to_location, "
            "quantity, notes, u.username AS created_by FROM app_movements m "
            "LEFT JOIN app_users u ON u.user_id = m.created_by WHERE event_id = %s",
            (event_id,),
        )
    ]
    sale_rows = [
        dict(row)
        for row in connection.execute(
            "SELECT timestamp, 'SALE' AS type, product_sku AS sku, location_id AS from_location, "
            "'' AS to_location, quantity, notes, u.username AS created_by FROM app_sales s "
            "LEFT JOIN app_users u ON u.user_id = s.created_by WHERE event_id = %s",
            (event_id,),
        )
    ]
    activity = sorted(movement_rows + sale_rows, key=lambda row: row["timestamp"])
    stock = stock_for_event(connection, event_id)
    openings = {
        (row["location_id"], row["sku"]): row["quantity"]
        for row in connection.execute(
            "SELECT location_id, sku, quantity FROM app_opening_stock WHERE event_id = %s",
            (event_id,),
        )
    }
    stock_in: defaultdict[tuple[str, str], int] = defaultdict(int)
    stock_out: defaultdict[tuple[str, str], int] = defaultdict(int)
    sold_by_location: defaultdict[tuple[str, str], int] = defaultdict(int)
    sold_by_product: defaultdict[str, int] = defaultdict(int)
    for row in movement_rows:
        stock_in[(row["to_location"], row["sku"])] += row["quantity"]
        stock_out[(row["from_location"], row["sku"])] += row["quantity"]
    for row in sale_rows:
        sold_by_location[(row["from_location"], row["sku"])] += row["quantity"]
        sold_by_product[row["sku"]] += row["quantity"]

    location_totals = []
    inventory = []
    for location in locations:
        location_id = location["location_id"]
        location_stock_in = sum(
            stock_in[(location_id, product["sku"])] for product in products
        )
        location_stock_out = sum(
            stock_out[(location_id, product["sku"])] for product in products
        )
        location_sold = sum(
            sold_by_location[(location_id, product["sku"])] for product in products
        )
        location_totals.append(
            {
                "location_id": location_id,
                "name": location["name"],
                "stock_in": location_stock_in,
                "stock_out": location_stock_out,
                "units_sold": location_sold,
                "current_stock": sum(
                    stock.get(location_id, {}).get(product["sku"], 0)
                    for product in products
                ),
            }
        )
        for product in products:
            sku = product["sku"]
            inventory.append(
                {
                    "location_id": location_id,
                    "sku": sku,
                    "opening": openings.get((location_id, sku), 0),
                    "stock_in": stock_in[(location_id, sku)],
                    "stock_out": stock_out[(location_id, sku)],
                    "units_sold": sold_by_location[(location_id, sku)],
                    "current_stock": stock.get(location_id, {}).get(sku, 0),
                }
            )
    product_totals = [
        {**product, "units_sold": sold_by_product[product["sku"]]}
        for product in products
    ]
    requests = [
        dict(row)
        for row in connection.execute(
            "SELECT request_id, timestamp, requesting_location, product_sku AS sku, quantity, status, "
            "fulfilled_from, notes, creator.username AS created_by, fulfiller.username AS fulfilled_by "
            "FROM app_requests r LEFT JOIN app_users creator ON creator.user_id = r.created_by "
            "LEFT JOIN app_users fulfiller ON fulfiller.user_id = r.fulfilled_by "
            "WHERE event_id = %s ORDER BY timestamp",
            (event_id,),
        )
    ]
    counts = [
        dict(row)
        for row in connection.execute(
            "SELECT location_id, product_sku AS sku, expected_quantity, physical_quantity, variance, "
            "timestamp, notes, u.username AS created_by FROM app_closing_counts c "
            "LEFT JOIN app_users u ON u.user_id = c.created_by WHERE event_id = %s ORDER BY timestamp",
            (event_id,),
        )
    ]
    return {
        "event": dict(event),
        "movement_count": len(movement_rows),
        "distributed_from_main": sum(
            row["quantity"]
            for row in movement_rows
            if row["from_location"] == "MAIN" and row["to_location"] != "MAIN"
        ),
        "locations": location_totals,
        "products": product_totals,
        "inventory": inventory,
        "requests": requests,
        "activity": activity,
        "closing_counts": counts,
    }


def build_csv(report: dict[str, Any]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Event", report["event"]["name"]])
    writer.writerow(["Total Stock Movements", report["movement_count"]])
    writer.writerow(["Total Stock Distributed from Main Stock", report["distributed_from_main"]])
    writer.writerow([])
    writer.writerow(["Location", "Stock Received", "Stock Transferred Out", "Units Sold", "Current Stock"])
    for row in report["locations"]:
        writer.writerow([row["name"], row["stock_in"], row["stock_out"], row["units_sold"], row["current_stock"]])
    writer.writerow([])
    writer.writerow(["SKU", "Product", "Variant", "Total Units Sold"])
    for row in report["products"]:
        writer.writerow([row["sku"], row["name"], row["variant"], row["units_sold"]])
    writer.writerow([])
    writer.writerow(["Location", "SKU", "Opening", "Stock In", "Stock Out", "Units Sold", "Current Stock"])
    for row in report["inventory"]:
        writer.writerow([row["location_id"], row["sku"], row["opening"], row["stock_in"], row["stock_out"], row["units_sold"], row["current_stock"]])
    writer.writerow([])
    writer.writerow(["Timestamp", "Type", "SKU", "From / Location", "To", "Quantity", "Notes", "Created By"])
    for row in report["activity"]:
        writer.writerow([row["timestamp"], row["type"], row["sku"], row["from_location"], row["to_location"], row["quantity"], row["notes"], row["created_by"] or ""])
    writer.writerow([])
    writer.writerow(["Request ID", "Timestamp", "Location", "SKU", "Quantity", "Status", "Supplier", "Notes"])
    for row in report["requests"]:
        writer.writerow([row["request_id"], row["timestamp"], row["requesting_location"], row["sku"], row["quantity"], row["status"], row["fulfilled_from"] or "", row["notes"]])
    writer.writerow([])
    writer.writerow(["Closing Count Location", "SKU", "Expected", "Physical", "Variance", "Timestamp", "Notes"])
    for row in report["closing_counts"]:
        writer.writerow([row["location_id"], row["sku"], row["expected_quantity"], row["physical_quantity"], row["variance"], row["timestamp"], row["notes"]])
    return output.getvalue().encode("utf-8-sig")


def build_pdf(report: dict[str, Any]) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as error:
        raise RuntimeError("PDF export requires the reportlab package") from error

    header_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d2721")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cfd7ce")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ])
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), rightMargin=12 * mm, leftMargin=12 * mm
    )
    styles = getSampleStyleSheet()
    content = [
        Paragraph(f"Event stock report: {escape(report['event']['name'])}", styles["Title"]),
        Spacer(1, 5 * mm),
        Paragraph(
            f"Transfers: {report['movement_count']} &nbsp; | &nbsp; "
            f"Distributed from MAIN: {report['distributed_from_main']}",
            styles["Normal"],
        ),
    ]
    sections = (
        (
            "Location totals",
            ["Location", "Received", "Transferred out", "Sold", "Current stock"],
            [[r["name"], r["stock_in"], r["stock_out"], r["units_sold"], r["current_stock"]] for r in report["locations"]],
        ),
        (
            "Product sales",
            ["SKU", "Product", "Variant", "Units sold"],
            [[r["sku"], r["name"], r["variant"], r["units_sold"]] for r in report["products"]],
        ),
        (
            "Calculated stock by location and product",
            ["Location", "SKU", "Opening", "Stock in", "Stock out", "Units sold", "Current stock"],
            [[r["location_id"], r["sku"], r["opening"], r["stock_in"], r["stock_out"], r["units_sold"], r["current_stock"]] for r in report["inventory"]],
        ),
        (
            "Activity history",
            ["Time", "Type", "SKU", "From / location", "To", "Qty", "Notes"],
            [[r["timestamp"], r["type"], r["sku"], r["from_location"], r["to_location"], r["quantity"], r["notes"]] for r in report["activity"]],
        ),
        (
            "Stock requests",
            ["Request", "Time", "Location", "SKU", "Qty", "Status", "Supplier"],
            [[r["request_id"], r["timestamp"], r["requesting_location"], r["sku"], r["quantity"], r["status"], r["fulfilled_from"] or "—"] for r in report["requests"]],
        ),
        (
            "Closing count reconciliation",
            ["Location", "SKU", "Expected", "Physical", "Variance", "Time"],
            [[r["location_id"], r["sku"], r["expected_quantity"], r["physical_quantity"], r["variance"], r["timestamp"]] for r in report["closing_counts"]],
        ),
    )
    for title, headers, rows in sections:
        content.extend([Spacer(1, 4 * mm), Paragraph(title, styles["Heading2"])])
        content.append(
            Table(
                [headers, *rows],
                repeatRows=1,
                style=TableStyle(
                    header_style.getCommands()
                    + [("FONTSIZE", (0, 0), (-1, -1), 7)]
                ),
            )
        )
    document.build(content)
    return buffer.getvalue()
