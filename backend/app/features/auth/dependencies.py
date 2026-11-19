from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.database import get_session
from app.features.auth import service
from app.features.auth.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    """Decode a bearer token and return its active user."""
    try:
        claims = decode_access_token(token)
        user_id = UUID(str(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError, TypeError) as error:
        raise _unauthorized() from error

    user = await service.get_user_by_id(session, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()

    return user