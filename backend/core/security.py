"""Security gating and permission checks for authenticated stockroom actions."""

from __future__ import annotations
import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone
from typing import Any, Annotated

from fastapi import Cookie, Depends, HTTPException, Request, Response

from backend.dependencies import Connection
from backend.core.config import cookie_is_secure as _cookie_is_secure
from backend.core.config import cors_origins

SESSION_COOKIE_NAME = "stockroom_session"
SESSION_MAX_AGE = 60 * 60 * 12
TEAM_ASSIGNABLE_PERMISSIONS = {
    "VIEW_EVENTS",
    "MANAGE_EVENTS",
    "VIEW_REPORTS",
    "MANAGE_STOCK",
    "RECORD_ACTIVITY",
    "VIEW_NOTIFICATIONS",
    "RECEIVE_NOTIFICATIONS",
}
DEFAULT_ROLE_PERMISSIONS = {
    "ADMIN": {
        "VIEW_EVENTS",
        "MANAGE_EVENTS",
        "VIEW_REPORTS",
        "MANAGE_STOCK",
        "RECORD_ACTIVITY",
        "MANAGE_USERS",
        "MANAGE_TEAMS",
        "VIEW_NOTIFICATIONS",
        "RECEIVE_NOTIFICATIONS",
    },
    "MANAGER": {
        "VIEW_EVENTS",
        "MANAGE_EVENTS",
        "VIEW_REPORTS",
        "MANAGE_STOCK",
        "RECORD_ACTIVITY",
        "MANAGE_TEAMS",
        "VIEW_NOTIFICATIONS",
        "RECEIVE_NOTIFICATIONS",
    },
    "STAFF": {
        "VIEW_EVENTS",
        "RECORD_ACTIVITY",
        "VIEW_NOTIFICATIONS",
        "RECEIVE_NOTIFICATIONS",
    },
}


def allowed_origins() -> list[str]:
    return cors_origins()


def cookie_is_secure() -> bool:
    return _cookie_is_secure()


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=cookie_is_secure(),
        samesite="strict",
        path="/",
    )


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _token_secret(connection) -> bytes:
    row = connection.execute(
        "SELECT value FROM app_settings WHERE key = 'token-secret-v1'"
    ).fetchone()
    if row:
        return bytes.fromhex(row["value"])
    secret = secrets.token_bytes(32)
    connection.execute(
        "INSERT INTO app_settings(key, value) VALUES ('token-secret-v1', %s) "
        "ON CONFLICT (key) DO NOTHING",
        (secret.hex(),),
    )
    row = connection.execute(
        "SELECT value FROM app_settings WHERE key = 'token-secret-v1'"
    ).fetchone()
    if row is None:
        raise RuntimeError("Could not initialize the session signing secret")
    return bytes.fromhex(row["value"])


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2_sha256${_base64url(salt)}${_base64url(digest)}"


def password_matches(password: str, encoded: str) -> bool:
    try:
        algorithm, salt_text, digest_text = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return hmac.compare_digest(actual, expected)


def issue_token(connection, user: dict[str, Any]) -> str:
    header = _base64url(b'{"alg":"HS256","typ":"JWT"}')
    claims = {
        "sub": user["user_id"],
        "username": user["username"],
        "role": user["role"],
        "exp": int(datetime.now(timezone.utc).timestamp()) + 60 * 60 * 12,
    }
    if user.get("team_id") is not None:
        claims["team_id"] = user["team_id"]
    payload = _base64url(json.dumps(claims, separators=(",", ":")).encode())
    body = f"{header}.{payload}"
    signature = hmac.new(_token_secret(connection), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_base64url(signature)}"


def _decode_token(connection, token: str) -> dict[str, Any]:
    try:
        header, payload, signature = token.split(".")
        body = f"{header}.{payload}"
        expected = _base64url(
            hmac.new(_token_secret(connection), body.encode(), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid signature")
        raw = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        claims = json.loads(raw)
        if int(claims["exp"]) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Expired token")
        return claims
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=401, detail="Invalid or expired sign-in token") from error


def permissions_for_user(user: dict[str, Any], connection) -> set[str]:
    permissions = set(DEFAULT_ROLE_PERMISSIONS.get(user["role"], set()))
    if user.get("team_id"):
        team = connection.execute(
            "SELECT permissions FROM app_teams WHERE team_id = %s",
            (user["team_id"],),
        ).fetchone()
        if team is not None:
            permissions.update(team["permissions"] or [])
    if permissions.intersection({"MANAGE_EVENTS", "MANAGE_STOCK", "VIEW_REPORTS"}):
        permissions.add("VIEW_EVENTS")
    if "RECEIVE_NOTIFICATIONS" in permissions:
        permissions.add("VIEW_NOTIFICATIONS")
    return permissions


def current_user(
    request: Request,
    connection: Connection,
    session: Annotated[str | None, Cookie(alias=SESSION_COOKIE_NAME)] = None,
) -> dict[str, Any]:
    if session is None:
        raise HTTPException(status_code=401, detail="Sign-in required")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin not in allowed_origins():
            raise HTTPException(status_code=403, detail="Request origin is not allowed")
    claims = _decode_token(connection, session)
    user = connection.execute(
        "SELECT user_id, username, role, team_id, active FROM app_users WHERE user_id = %s",
        (claims["sub"],),
    ).fetchone()
    if user is None or not user["active"]:
        raise HTTPException(status_code=401, detail="Account is disabled")
    user_payload = dict(user)
    user_payload["permissions"] = sorted(permissions_for_user(user_payload, connection))
    return user_payload


CurrentUser = Annotated[dict[str, Any], Depends(current_user)]


def user_has_permission(user: dict[str, Any], permission: str) -> bool:
    return permission in set(user.get("permissions", []))


def require_manager(user: CurrentUser) -> dict[str, Any]:
    if user_has_permission(user, "MANAGE_EVENTS"):
        return user
    raise HTTPException(status_code=403, detail="Manager or administrator access required")


def require_stock_manager(user: CurrentUser) -> dict[str, Any]:
    if user_has_permission(user, "MANAGE_STOCK"):
        return user
    raise HTTPException(status_code=403, detail="Stock management permission required")


def require_record_activity(user: CurrentUser) -> dict[str, Any]:
    if user_has_permission(user, "RECORD_ACTIVITY"):
        return user
    raise HTTPException(status_code=403, detail="Stock activity permission required")


def require_report_access(user: CurrentUser) -> dict[str, Any]:
    if user_has_permission(user, "VIEW_REPORTS"):
        return user
    raise HTTPException(status_code=403, detail="Report access permission required")


def require_admin(user: CurrentUser) -> dict[str, Any]:
    if user["role"] == "ADMIN":
        return user
    raise HTTPException(status_code=403, detail="Administrator access required")


def require_team_manager(user: CurrentUser) -> dict[str, Any]:
    if user_has_permission(user, "MANAGE_TEAMS"):
        return user
    raise HTTPException(status_code=403, detail="Team management permission required")


Manager = Annotated[dict[str, Any], Depends(require_manager)]
StockManager = Annotated[dict[str, Any], Depends(require_stock_manager)]
ActivityUser = Annotated[dict[str, Any], Depends(require_record_activity)]
ReportUser = Annotated[dict[str, Any], Depends(require_report_access)]
TeamManager = Annotated[dict[str, Any], Depends(require_team_manager)]
Admin = Annotated[dict[str, Any], Depends(require_admin)]
