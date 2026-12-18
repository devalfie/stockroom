"""User and team service logic for permissions, roles, and setup management."""

from __future__ import annotations
import uuid
from typing import Any, Sequence

from fastapi import HTTPException
from psycopg import Connection as PsycopgConnection
from psycopg.errors import UniqueViolation

from backend.core.database import transaction
from backend.core.security import TEAM_ASSIGNABLE_PERMISSIONS, hash_password
from backend.schemas import TeamInput, UserInput
from backend.services.ledger import utc_now

def _normalize_permissions(values: Sequence[str]) -> list[str]:
    permissions: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        permission = str(value).strip().upper()
        if permission not in TEAM_ASSIGNABLE_PERMISSIONS:
            raise HTTPException(
                status_code=422,
                detail=f"Permission {permission or '(blank)'} cannot be assigned to a team",
            )
        if permission not in seen:
            seen.add(permission)
            permissions.append(permission)
    return permissions


def list_teams(connection: PsycopgConnection[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in connection.execute(
            "SELECT team_id, name, description, permissions, created_by FROM app_teams ORDER BY name"
        )
    ]


def create_team(
    connection: PsycopgConnection[dict[str, Any]],
    payload: TeamInput,
    user: dict[str, Any],
) -> dict[str, Any]:
    team_name = payload.name.strip()
    if not team_name:
        raise HTTPException(status_code=422, detail="Team name is required")
    permissions = _normalize_permissions(payload.permissions)
    team_id = str(uuid.uuid4())
    try:
        connection.execute(
            "INSERT INTO app_teams(team_id, name, description, permissions, created_by) "
            "VALUES (%s, %s, %s, %s, %s)",
            (team_id, team_name, payload.description.strip(), permissions, user["user_id"]),
        )
    except UniqueViolation as error:
        raise HTTPException(status_code=409, detail="Team name already exists") from error
    return {
        "team_id": team_id,
        "name": team_name,
        "description": payload.description.strip(),
        "permissions": permissions,
    }


def update_team(
    connection: PsycopgConnection[dict[str, Any]],
    team_id: str,
    payload: TeamInput,
) -> dict[str, Any]:
    team_name = payload.name.strip()
    if not team_name:
        raise HTTPException(status_code=422, detail="Team name is required")
    permissions = _normalize_permissions(payload.permissions)
    try:
        cursor = connection.execute(
            "UPDATE app_teams SET name = %s, description = %s, permissions = %s "
            "WHERE team_id = %s",
            (team_name, payload.description.strip(), permissions, team_id),
        )
    except UniqueViolation as error:
        raise HTTPException(status_code=409, detail="Team name already exists") from error
    if cursor.rowcount != 1:
        raise HTTPException(status_code=404, detail="Team not found")
    return {
        "team_id": team_id,
        "name": team_name,
        "description": payload.description.strip(),
        "permissions": permissions,
    }


def list_users(connection: PsycopgConnection[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT
            u.user_id,
            u.username,
            u.role,
            u.active,
            u.created_at,
            u.team_id,
            t.name AS team_name,
            COALESCE(t.permissions, '{}') AS team_permissions
        FROM app_users u
        LEFT JOIN app_teams t ON t.team_id = u.team_id
        ORDER BY u.username
        """
    )
    users: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["team_permissions"] = list(row["team_permissions"] or [])
        users.append(item)
    return users


def create_user(
    connection: PsycopgConnection[dict[str, Any]],
    payload: UserInput,
) -> dict[str, Any]:
    user_id = str(uuid.uuid4())
    if not payload.username.strip():
        raise HTTPException(status_code=422, detail="Username is required")
    team_id = payload.team_id.strip() if payload.team_id else None
    if team_id:
        team = connection.execute(
            "SELECT 1 FROM app_teams WHERE team_id = %s",
            (team_id,),
        ).fetchone()
        if team is None:
            raise HTTPException(status_code=404, detail="Team not found")
    try:
        with transaction(connection):
            connection.execute(
                "INSERT INTO app_users(user_id, username, password_hash, role, team_id, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (user_id, payload.username.strip(), hash_password(payload.password), payload.role, team_id, utc_now()),
            )
    except UniqueViolation as error:
        raise HTTPException(status_code=409, detail="Username already exists") from error
    return {
        "user_id": user_id,
        "username": payload.username.strip(),
        "role": payload.role,
        "team_id": team_id,
        "active": True,
    }


def set_user_team(
    connection: PsycopgConnection[dict[str, Any]],
    user_id: str,
    team_id: str | None,
) -> dict[str, Any]:
    if team_id is not None:
        team = connection.execute(
            "SELECT 1 FROM app_teams WHERE team_id = %s",
            (team_id,),
        ).fetchone()
        if team is None:
            raise HTTPException(status_code=404, detail="Team not found")
    cursor = connection.execute(
        "UPDATE app_users SET team_id = %s WHERE user_id = %s",
        (team_id, user_id),
    )
    if cursor.rowcount != 1:
        raise HTTPException(status_code=404, detail="User not found")
    return {"user_id": user_id, "team_id": team_id}


def set_user_active(
    connection: PsycopgConnection[dict[str, Any]],
    user_id: str,
    active: bool,
    user: dict[str, Any],
) -> dict[str, Any]:
    if user_id == user["user_id"] and not active:
        raise HTTPException(status_code=422, detail="You cannot disable your own account")
    cursor = connection.execute(
        "UPDATE app_users SET active = %s WHERE user_id = %s",
        (active, user_id),
    )
    if cursor.rowcount != 1:
        raise HTTPException(status_code=404, detail="User not found")
    return {"user_id": user_id, "active": active}
