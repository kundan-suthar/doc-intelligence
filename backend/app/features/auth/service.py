from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from app.features.auth import repository
from app.features.auth.models import User
from app.core.security import hash_password, verify_password

_DUMMY_PASSWORD_HASH = hash_password("invalid-login-placeholder")


class EmailAlreadyExistsError(Exception):
    """Raised when registration uses an email already in the database."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid or the account is inactive."""


async def get_user_by_id(session: AsyncSession, user_id: UUID) -> User | None:
    """Return a user by ID, if present."""
    return await repository.get_by_id(session, user_id)


async def authenticate_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> User:
    """Return an active user after verifying credentials."""
    normalized_email = email.strip().lower()
    user = await repository.get_by_email(session, normalized_email)
    hashed_password = user.hashed_password if user is not None else _DUMMY_PASSWORD_HASH
    password_matches = verify_password(password, hashed_password)

    if user is None or not password_matches or not user.is_active:
        raise InvalidCredentialsError

    return user


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> User:
    """Create a user with a normalized email and securely hashed password."""
    normalized_email = email.strip().lower()
    if await repository.get_by_email(session, normalized_email) is not None:
        raise EmailAlreadyExistsError(normalized_email)

    try:
        user = await repository.create(
            session,
            email=normalized_email,
            hashed_password=hash_password(password),
        )
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise EmailAlreadyExistsError(normalized_email) from error

    return user