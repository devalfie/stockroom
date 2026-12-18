"""Authentication endpoints for setup, sign-in, and session management."""

from __future__ import annotations
from typing import Annotated

from fastapi import APIRouter, Header
from fastapi.responses import Response

from backend.core.security import CurrentUser, current_user
from backend.dependencies import Connection
from backend.schemas import Bootstrap, Credentials
from backend.services import auth as auth_service
from backend.services.events import setup_status as get_setup_status

router = APIRouter()


@router.get("/api/setup/status")
def setup_status(connection: Connection) -> dict[str, bool]:
    return get_setup_status(connection)


@router.post("/api/auth/bootstrap")
def bootstrap(
    payload: Bootstrap,
    response: Response,
    connection: Connection,
    setup_token: Annotated[str | None, Header(alias="X-Setup-Token")] = None,
):
    return auth_service.bootstrap_admin(connection, payload, response, setup_token)


@router.post("/api/auth/login")
def login(payload: Credentials, response: Response, connection: Connection):
    return auth_service.login(connection, payload, response)


@router.post("/api/auth/logout")
def logout(response: Response, _: CurrentUser):
    return auth_service.logout(response)


@router.get("/api/auth/me")
def me(user: CurrentUser):
    return user
