"""Compatibility exports for authentication helpers moved to :mod:`backend.core`."""

from backend.core.security import (
    Admin,
    CurrentUser,
    Manager,
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE,
    allowed_origins,
    cookie_is_secure,
    current_user,
    hash_password,
    issue_token,
    password_matches,
    require_admin,
    require_manager,
    set_session_cookie,
)
