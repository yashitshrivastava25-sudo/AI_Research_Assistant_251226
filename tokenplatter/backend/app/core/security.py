from dataclasses import dataclass
from typing import Any

import firebase_admin
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials

from app.core.config import Settings, get_settings
from app.core.errors import AppError

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified user identity derived from a Firebase ID token."""

    uid: str
    email: str
    name: str | None = None
    picture: str | None = None


def _ensure_firebase_app(settings: Settings) -> None:
    """Initialize Firebase Admin SDK once if not already initialized."""
    if firebase_admin._apps:
        return
    if settings.google_application_credentials:
        cred = credentials.Certificate(settings.google_application_credentials)
        firebase_admin.initialize_app(
            cred,
            {"projectId": settings.firebase_project_id} if settings.firebase_project_id else None,
        )
    elif settings.firebase_project_id:
        firebase_admin.initialize_app(options={"projectId": settings.firebase_project_id})
    else:
        firebase_admin.initialize_app()


def verify_firebase_token(id_token: str, settings: Settings) -> dict[str, Any]:
    """Verify a Firebase ID token and return decoded claims."""
    _ensure_firebase_app(settings)
    decoded: dict[str, Any] = firebase_auth.verify_id_token(id_token)
    return decoded


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """FastAPI dependency that verifies Firebase ID token and enforces allowlist."""
    if settings.dev_auth_bypass:
        return AuthenticatedUser(
            uid=settings.dev_user_id,
            email=settings.dev_user_email.lower(),
            name=settings.dev_user_name,
        )

    if creds is None or not creds.credentials:
        raise AppError(
            code="UNAUTHORIZED",
            message="Authentication credentials were not provided.",
            status_code=401,
        )

    try:
        claims = verify_firebase_token(creds.credentials, settings)
    except Exception as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Invalid or expired authentication token.",
            status_code=401,
        ) from exc

    uid = claims.get("uid") or claims.get("sub")
    email = (claims.get("email") or "").lower()
    if not uid or not email:
        raise AppError(
            code="INVALID_TOKEN_CLAIMS",
            message="Token is missing required user identity claims.",
            status_code=401,
        )

    allowlist = settings.allowed_email_set
    if allowlist and email not in allowlist:
        raise AppError(
            code="FORBIDDEN",
            message="Your account is not authorized to access this application.",
            status_code=403,
        )

    return AuthenticatedUser(
        uid=str(uid),
        email=email,
        name=claims.get("name"),
        picture=claims.get("picture"),
    )
