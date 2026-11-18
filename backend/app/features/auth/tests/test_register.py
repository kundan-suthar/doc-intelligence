from httpx import AsyncClient


async def test_register_user_returns_public_profile(client: AsyncClient) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "Person@Example.com", "password": "long-password"},
    )

    assert response.status_code == 201
    assert response.json()["email"] == "person@example.com"
    assert response.json()["is_active"] is True
    assert "password" not in response.json()
    assert "hashed_password" not in response.json()


async def test_register_duplicate_email_returns_conflict(
    client: AsyncClient,
) -> None:
    payload = {"email": "person@example.com", "password": "long-password"}
    first_response = await client.post("/auth/register", json=payload)
    duplicate_response = await client.post(
        "/auth/register",
        json={"email": "PERSON@example.com", "password": "another-password"},
    )

    assert first_response.status_code == 201
    assert duplicate_response.status_code == 409


async def test_register_invalid_email_returns_validation_error(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "not-an-email", "password": "long-password"},
    )

    assert response.status_code == 422