from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Return an Argon2 hash for a plaintext password."""
    return _password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Return whether a plaintext password matches its stored hash."""
    return _password_hash.verify(password, hashed_password)


def verify_password_and_update(
    password: str,
    hashed_password: str,
) -> tuple[bool, str | None]:
    """Verify a password and return a replacement hash when the policy changed."""
    return _password_hash.verify_and_update(password, hashed_password)


def create_access_token(
    subject: str | UUID,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed access token for a user subject."""
    issued_at = datetime.now(UTC)
    expires_at = issued_at + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    claims = {
        "sub": str(subject),
        "exp": expires_at,
        "iat": issued_at,
        "type": "access",
    }
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode an access token and validate its required claims and token type."""
    claims = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
        options={"require": ["sub", "exp", "iat", "type"]},
    )
    if claims["type"] != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return claims