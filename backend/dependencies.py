"""Reusable FastAPI dependencies for database access and request context."""

from __future__ import annotations
from typing import Annotated, Any, Generator

from fastapi import Depends
from psycopg import Connection as PsycopgConnection

from backend.core.database import get_pool


def get_connection() -> Generator[PsycopgConnection[dict[str, Any]], None, None]:
    with get_pool().connection() as connection:
        yield connection


Connection = Annotated[
    PsycopgConnection[dict[str, Any]], Depends(get_connection)
]
