from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.models import User


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    """Return the user with this normalized email, if present."""
    return await session.scalar(select(User).where(User.email == email))


async def create(
    session: AsyncSession,
    *,
    email: str,
    hashed_password: str,
) -> User:
    """Add and flush a new user in the current transaction."""
    user = User(email=email, hashed_password=hashed_password)
    session.add(user)
    await session.flush()
    await session.refresh(user)
    return user