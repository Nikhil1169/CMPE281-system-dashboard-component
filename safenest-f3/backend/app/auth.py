import base64
import hashlib
import hmac
import json
import time

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.errors import AppError
from app.models import User

# Roles that see every house: staff, and the platform's service role (Table 38 "sv").
ALL_HOUSE_ROLES = {"staff", "service"}


def parse_token(
    authorization: str | None = Header(default=None),
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


def _b64url(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def platform_user(token: str) -> User | None:
    """A service token from the SafeNest dashboard (F1): HS256 JWT with aud "f3".

    It carries the caller's role and house list, so F3 scopes every query exactly as for its own
    users. Returns None when the token is not a platform token; raises 401 when it is one but is
    invalid or expired. The User is transient (never added to the session).
    """
    if not settings.jwt_secret or token.count(".") != 2:
        return None
    head, body, sig = token.split(".")
    try:
        header = json.loads(_b64url(head))
        claims = json.loads(_b64url(body))
        given = _b64url(sig)
    except (ValueError, json.JSONDecodeError):
        raise AppError("unauthorized", "Invalid token", 401)
    expected = hmac.new(settings.jwt_secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    if header.get("alg") != "HS256" or not hmac.compare_digest(given, expected):
        raise AppError("unauthorized", "Invalid token", 401)
    if claims.get("aud") != "f3" or float(claims.get("exp", 0)) < time.time():
        raise AppError("unauthorized", "Token expired or not meant for the alert monitor", 401)
    return User(
        id=str(claims.get("sub", "service")),
        email=claims.get("email") or claims.get("name") or str(claims.get("sub", "service")),
        role=claims.get("role", "service"),
        house_ids=",".join(claims.get("houses") or []),
        token="",
        name=claims.get("name", ""),
    )


def get_current_user(
    token: str | None = Depends(parse_token),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise AppError("unauthorized", "Missing bearer token", 401)
    user = platform_user(token)
    if user is None:
        user = db.query(User).filter(User.token == token).one_or_none()
    if not user:
        raise AppError("unauthorized", "Invalid token", 401)
    return user


def get_optional_user(
    token: str | None = Depends(parse_token),
    db: Session = Depends(get_db),
) -> User | None:
    """None when no bearer token was sent (care-center link access); 401 for a bad token."""
    if not token:
        return None
    return get_current_user(token, db)


def house_ids_for(user: User) -> list[str] | None:
    """None means all houses (staff and the platform service role)."""
    if user.role in ALL_HOUSE_ROLES:
        return None
    return [h for h in user.house_ids.split(",") if h]


def assert_house_access(user: User, house_id: str):
    allowed = house_ids_for(user)
    if allowed is not None and house_id not in allowed:
        raise AppError("forbidden", "Owners may only access their own houses", 403)
