from __future__ import annotations

import argparse

from backend.core.database import DatabasePool, initialize, open_pool
from backend.services.demo_data import seed_demo_event


def seed_mock_data(event_id: str, pool: DatabasePool) -> None:
    with pool.connection() as connection:
        seed_demo_event(connection, event_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed an empty Stockroom event with demo data.")
    parser.add_argument("event_id", help="ID of the empty event to seed")
    args = parser.parse_args()
    pool = open_pool()
    try:
        initialize(pool)
        seed_mock_data(args.event_id, pool)
    finally:
        pool.close()


if __name__ == "__main__":
    main()
