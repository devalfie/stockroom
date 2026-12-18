"""User and team management endpoints for access control and roles."""

from __future__ import annotations
from fastapi import APIRouter, Depends

from backend.core.security import (
    Admin,
    TeamManager,
    require_admin,
    require_team_manager,
)
from backend.dependencies import Connection
from backend.schemas import TeamInput, UserInput, UserTeamInput
from backend.services import users as user_service

router = APIRouter()


@router.get("/api/teams", dependencies=[Depends(require_team_manager)])
def list_teams(connection: Connection):
    return user_service.list_teams(connection)


@router.post("/api/teams", status_code=201, dependencies=[Depends(require_team_manager)])
def create_team(payload: TeamInput, connection: Connection, user: TeamManager):
    return user_service.create_team(connection, payload, user)


@router.patch("/api/teams/{team_id}", dependencies=[Depends(require_team_manager)])
def update_team(team_id: str, payload: TeamInput, connection: Connection):
    return user_service.update_team(connection, team_id, payload)


@router.get("/api/users", dependencies=[Depends(require_team_manager)])
def list_users(connection: Connection):
    return user_service.list_users(connection)


@router.post("/api/users", status_code=201, dependencies=[Depends(require_admin)])
def create_user(payload: UserInput, connection: Connection):
    return user_service.create_user(connection, payload)


@router.patch(
    "/api/users/{user_id}/team",
    dependencies=[Depends(require_team_manager)],
)
def set_user_team(
    user_id: str, payload: UserTeamInput, connection: Connection
):
    return user_service.set_user_team(connection, user_id, payload.team_id)


@router.patch("/api/users/{user_id}/active")
def set_user_active(
    user_id: str, active: bool, connection: Connection, user: Admin
):
    return user_service.set_user_active(connection, user_id, active, user)
