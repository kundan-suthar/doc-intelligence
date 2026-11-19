from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import create_access_token
from app.features.auth.models import User


async def test_users_me_rejects_missing_token(client: AsyncClient) -> None:
    response = await client.get("/users/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_users_me_rejects_bad_token(client: AsyncClient) -> None:
    response = await client.get(
        "/users/me",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_users_me_rejects_expired_token(client: AsyncClient) -> None:
    registration = await client.post(
        "/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )
    token = create_access_token(
        registration.json()["id"],
        expires_delta=timedelta(seconds=-1),
    )

    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_users_me_returns_profile_for_valid_token(
    client: AsyncClient,
) -> None:
    await client.post(
        "/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )
    login = await client.post(
        "/auth/login",
        data={"username": "person@example.com", "password": "long-password"},
    )
    token = login.json()["access_token"]

    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "person@example.com"
    assert "hashed_password" not in response.json()


async def test_users_me_rejects_inactive_user(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    registration = await client.post(
        "/auth/register",
        json={"email": "person@example.com", "password": "long-password"},
    )
    token = create_access_token(registration.json()["id"])

    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "person@example.com")
        )
        assert user is not None
        user.is_active = False
        await session.commit()

    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"