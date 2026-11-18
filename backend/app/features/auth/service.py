from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from pwdlib import PasswordHash

from app.features.auth import repository
from app.features.auth.models import User

password_hasher = PasswordHash.recommended()


class EmailAlreadyExistsError(Exception):
    """Raised when registration uses an email already in the database."""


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
            hashed_password=password_hasher.hash(password),
        )
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise EmailAlreadyExistsError(normalized_email) from error

    return user