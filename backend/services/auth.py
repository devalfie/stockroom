"""Authentication service logic for session setup and account verification."""

from __future__ import annotations
import secrets
import uuid
from typing import Any

from fastapi import HTTPException, Response
from psycopg import Connection as PsycopgConnection

from backend.core.config import bootstrap_token
from backend.core.database import transaction
from backend.core.security import (
    SESSION_COOKIE_NAME,
    hash_password,
    issue_token,
    password_matches,
    permissions_for_user,
    set_session_cookie,
)
from backend.schemas import Bootstrap, Credentials
from backend.services.ledger import utc_now


def bootstrap_admin(
    connection: PsycopgConnection[dict[str, Any]],
    payload: Bootstrap,
    response: Response,
    setup_token: str | None,
) -> dict[str, Any]:
    expected_token = bootstrap_token()
    if len(expected_token) < 32:
        raise HTTPException(
            status_code=503,
            detail="Initial setup is disabled until a strong STOCKROOM_BOOTSTRAP_TOKEN is configured",
        )
    if setup_token is None or not secrets.compare_digest(
        setup_token.encode("utf-8"), expected_token.encode("utf-8")
    ):
        raise HTTPException(status_code=403, detail="Invalid setup token")
    if not payload.username.strip():
        raise HTTPException(status_code=422, detail="Username is required")
    with transaction(connection):
        connection.execute("LOCK TABLE app_users IN SHARE ROW EXCLUSIVE MODE")
        if connection.execute("SELECT 1 FROM app_users LIMIT 1").fetchone():
            raise HTTPException(status_code=409, detail="Initial administrator has already been created")
        user = {
            "user_id": str(uuid.uuid4()),
            "username": payload.username.strip(),
            "role": "ADMIN",
            "team_id": None,
        }
        connection.execute(
            "INSERT INTO app_users(user_id, username, password_hash, role, created_at) "
            "VALUES (%s, %s, %s, 'ADMIN', %s)",
            (user["user_id"], user["username"], hash_password(payload.password), utc_now()),
        )
    set_session_cookie(response, issue_token(connection, user))
    return {
        "user": {
            **user,
            "permissions": sorted(permissions_for_user(user, connection)),
        }
    }


def login(
    connection: PsycopgConnection[dict[str, Any]],
    payload: Credentials,
    response: Response,
) -> dict[str, Any]:
    row = connection.execute(
        "SELECT user_id, username, password_hash, role, team_id, active FROM app_users "
        "WHERE lower(username) = lower(%s)",
        (payload.username.strip(),),
    ).fetchone()
    if row is None or not row["active"] or not password_matches(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    user = {
        "user_id": row["user_id"],
        "username": row["username"],
        "role": row["role"],
        "team_id": row["team_id"],
    }
    set_session_cookie(response, issue_token(connection, user))
    return {
        "user": {
            **user,
            "permissions": sorted(permissions_for_user(user, connection)),
        }
    }


def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="strict")
    return {"status": "ok"}
