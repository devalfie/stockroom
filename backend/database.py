"""Compatibility exports for the database helpers moved to :mod:`backend.core`."""

from backend.core import database as _database
from backend.core.database import (
    DatabasePool,
    apply_schema_migrations,
    SCHEMA,
    get_pool,
    initialize,
    open_pool,
    read_transaction,
    set_pool,
    transaction,
)


def __getattr__(name: str):
    if name == "DB_POOL":
        return _database.DB_POOL
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
