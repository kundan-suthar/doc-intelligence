from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import decode_access_token
from app.features.auth.models import User


async def test_login_returns_public_profile(client: AsyncClient) -> None:
    registration = await client.post(
        "/auth/register",
        json={"email": "Person@Example.com", "password": "long-password"},
    )

    response = await client.post(
        "/auth/login",
        data={"username": "person@example.com", "password": "long-password"},
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    claims = decode_access_token(response.json()["access_token"])
    assert claims["sub"] == registration.json()["id"]
    assert claims["type"] == "access"
    assert "iat" in claims
    assert "exp" in claims


async def test_login_returns_same_error_for_unknown_email_and_wrong_password(
    client: AsyncClient,
) -> None:
    await client.post(
        "/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )

    wrong_password = await client.post(
        "/auth/login",
        data={"username": "person@example.com", "password": "wrong-password"},
    )
    unknown_email = await client.post(
        "/auth/login",
        data={"username": "unknown@example.com", "password": "long-password"},
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.headers["www-authenticate"] == "Bearer"
    assert unknown_email.headers["www-authenticate"] == "Bearer"


async def test_login_rejects_inactive_user(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await client.post(
        "/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )
    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "person@example.com")
        )
        assert user is not None
        user.is_active = False
        await session.commit()

    response = await client.post(
        "/auth/login",
        data={"username": "person@example.com", "password": "long-password"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Incorrect email or password"}