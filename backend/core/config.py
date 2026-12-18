"""Configuration values for database access, security settings, and CORS."""

from __future__ import annotations
import os


def bootstrap_token() -> str:
    return os.getenv("STOCKROOM_BOOTSTRAP_TOKEN", "")


def cors_origins() -> list[str]:
    return [
        origin.strip()
        for origin in os.getenv(
            "STOCKROOM_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:8000,http://127.0.0.1:8000",
        ).split(",")
        if origin.strip()
    ]


def cookie_is_secure() -> bool:
    return os.getenv("STOCKROOM_COOKIE_SECURE", "true").strip().lower() not in {
        "0", "false", "no", "off",
    }


def database_url(override: str | None = None) -> str:
    return override or os.getenv("DATABASE_URL", "")


def database_pool_min(override: int | None = None) -> int:
    return override if override is not None else int(os.getenv("STOCKROOM_DB_POOL_MIN", "2"))


def database_pool_max(override: int | None = None) -> int:
    return override if override is not None else int(os.getenv("STOCKROOM_DB_POOL_MAX", "25"))
