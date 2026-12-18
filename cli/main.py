from __future__ import annotations

from fastapi import HTTPException

from backend.database import initialize, open_pool
from cli.system import MerchandiseSystem, list_events


def ask_int(prompt: str) -> int:
    while True:
        try:
            return int(input(prompt).strip())
        except ValueError:
            print("Invalid input. Please enter an integer.")


def select_event(events: list[dict[str, str]]) -> dict[str, str] | None:
    print("\n=== Select Stockroom event ===")
    for index, event in enumerate(events, start=1):
        print(f"{index}. {event['name']} ({event['status']})")
    print("0. Exit")
    while True:
        selection = ask_int("Select event: ")
        if selection == 0:
            return None
        if 1 <= selection <= len(events):
            return events[selection - 1]
        print("Choose one of the listed events.")


def show_menu(event_name: str) -> None:
    print(f"\n=== Merchandise Stock Movement System · {event_name} ===")
    print("1. Add Product")
    print("2. Add Location")
    print("3. Set Opening Stock")
    print("4. Record Transfer / Movement")
    print("5. Record Sale")
    print("6. Raise Stock Request")
    print("7. Fulfill Stock Request")
    print("8. View Calculated Stock Levels")
    print("9. View Movement & Sales History")
    print("10. Export Event Report (CSV)")
    print("11. View Stock Requests")
    print("12. Cancel Pending Stock Request")
    print("0. Exit")


def run() -> None:
    pool = open_pool(min_size=1, max_size=2)
    try:
        initialize(pool)
        events = list_events(pool)
        if not events:
            print("No events exist. Sign in to the web app and create an event first.")
            return
        event = select_event(events)
        if event is None:
            return
        system = MerchandiseSystem(event["event_id"], pool)
        try:
            while True:
                system.load()
                show_menu(event["name"])
                choice = input("Select option: ").strip()
                try:
                    if choice == "1":
                        sku = input("SKU: ")
                        product = system.add_product(
                            sku,
                            input("Name: "),
                            input("Variant (e.g. Size/Color): "),
                            input("Description (optional): "),
                        )
                        print(f"Product {product.sku} added successfully.")
                    elif choice == "2":
                        location = system.add_location(
                            input("Location ID (e.g. MAIN, STAND1): "),
                            input("Location Name: "),
                        )
                        print(f"Location {location.location_id} added successfully.")
                    elif choice == "3":
                        system.set_opening_stock(
                            input("Location ID: "),
                            input("SKU: "),
                            ask_int("Opening Quantity: "),
                        )
                        print("Opening stock configured.")
                    elif choice == "4":
                        movement = system.record_movement(
                            input("From Location ID: "),
                            input("To Location ID: "),
                            input("SKU: "),
                            ask_int("Quantity to Move: "),
                            input("Notes (optional): "),
                        )
                        print(f"Transfer {movement.movement_id} recorded.")
                    elif choice == "5":
                        sale = system.record_sale(
                            input("Stand Location ID: "),
                            input("SKU: "),
                            ask_int("Quantity Sold: "),
                            input("Notes (optional): "),
                        )
                        print(f"Recorded sale of {sale.quantity} at {sale.location_id}.")
                    elif choice == "6":
                        request = system.raise_request(
                            input("Requesting Location ID: "),
                            input("SKU: "),
                            ask_int("Quantity Requested: "),
                            input("Notes (optional): "),
                        )
                        print(f"Stock request raised [ID: {request.request_id}].")
                    elif choice == "7":
                        request_id = input("Request ID to Fulfill: ").strip()
                        movement = system.fulfill_request(
                            request_id, input("Supplying Location ID: ")
                        )
                        print(f"Request {request_id} fulfilled as {movement.movement_id}.")
                    elif choice == "8":
                        print("\n--- Calculated Current Stock Levels ---")
                        print(f"{'Location':<12} {'SKU':<18} {'Calculated Stock':>16}")
                        print("-" * 48)
                        for location in sorted(system.locations):
                            for sku in sorted(system.products):
                                stock = system.get_calculated_stock(location, sku)
                                print(f"{location:<12} {sku:<18} {stock:>16}")
                    elif choice == "9":
                        print("\n--- Movement & Sales History ---")
                        history = [
                            (
                                movement.timestamp,
                                "TRANSFER",
                                f"{movement.product_sku} ({movement.quantity})",
                                f"{movement.from_location} -> {movement.to_location}",
                            )
                            for movement in system.movements
                        ]
                        history.extend(
                            (
                                sale.timestamp,
                                "SALE",
                                f"{sale.product_sku} ({sale.quantity})",
                                f"At {sale.location_id}",
                            )
                            for sale in system.sales
                        )
                        for item in sorted(history, key=lambda row: row[0]):
                            print(f"[{item[0]}] {item[1]:<10} | {item[2]:<20} | {item[3]}")
                    elif choice == "10":
                        system.export_report_csv()
                        print("Event report successfully exported to event_report.csv.")
                    elif choice == "11":
                        print("\n--- Stock Requests ---")
                        if not system.requests:
                            print("No stock requests have been raised.")
                        for request in system.requests:
                            print(
                                f"[{request.request_id}] {request.timestamp} | "
                                f"{request.requesting_location} requested {request.quantity}x "
                                f"{request.product_sku} | {request.status} | "
                                f"Supplied from: {request.fulfilled_from or '-'} | {request.notes}"
                            )
                    elif choice == "12":
                        request_id = input("Request ID to cancel: ").strip()
                        system.cancel_request(request_id)
                        print(f"Request {request_id} cancelled.")
                    elif choice == "0":
                        print("Goodbye!")
                        return
                    else:
                        print("Invalid menu option. Please choose one of the listed options.")
                except ValueError as error:
                    print(f"Error: {error}")
                except HTTPException as error:
                    print(f"Error: {error.detail}")
        finally:
            system.close()
    finally:
        pool.close()


if __name__ == "__main__":
    run()
