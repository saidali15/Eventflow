import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Request, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.models import User

PASSWORDS = PasswordHasher()
COOKIE = "eventflow_session"


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def unauthorized():
    return Problem(401, "AUTHENTICATION_REQUIRED", "Valid credentials are required.")


def missing():
    return Problem(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")


async def password_hash(password: str) -> str:
    return await run_in_threadpool(PASSWORDS.hash, password)


async def valid_password(password: str, encoded: str) -> bool:
    try:
        return await run_in_threadpool(PASSWORDS.verify, encoded, password)
    except VerificationError:
        return False


def set_session(response: Response, user: User):
    config = settings()
    token = jwt.encode(
        {
            "sub": str(user.id),
            "exp": datetime.now(UTC) + timedelta(minutes=config.token_minutes),
            "iss": "eventflow",
            "aud": "eventflow-management",
        },
        config.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=config.app_env == "production",
        samesite="strict",
        path="/api/v1",
        max_age=config.token_minutes * 60,
    )
    response.headers["Cache-Control"] = "no-store"


def check_origin(request: Request):
    origin = request.headers.get("origin")
    if origin not in settings().cors_origins:
        raise Problem(403, "ORIGIN_DENIED", "A trusted browser origin is required.")


async def current_user(request: Request, session):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        check_origin(request)
    try:
        claims = jwt.decode(
            request.cookies.get(COOKIE, ""),
            settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="eventflow",
            audience="eventflow-management",
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized() from None
    user = await session.scalar(select(User).where(User.id == user_id, User.is_active))
    if user is None:
        raise unauthorized()
    return user


def key_digest(secret: str) -> str:
    pepper = settings().api_key_pepper.get_secret_value().encode()
    return hmac.new(pepper, secret.encode(), hashlib.sha256).hexdigest()


def new_key():
    prefix = "ef_" + secrets.token_hex(10)
    secret = secrets.token_urlsafe(32)
    return prefix, key_digest(secret), f"{prefix}.{secret}"
