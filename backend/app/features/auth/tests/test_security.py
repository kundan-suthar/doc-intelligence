from datetime import timedelta

import jwt
import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
    verify_password_and_update,
)


def test_hash_password_returns_verifiable_argon2_hash() -> None:
    password = "long-password"

    hashed_password = hash_password(password)

    assert hashed_password.startswith("$argon2")
    assert hashed_password != password
    assert verify_password(password, hashed_password)


def test_verify_password_rejects_incorrect_password() -> None:
    hashed_password = hash_password("long-password")

    assert not verify_password("wrong-password", hashed_password)


def test_verify_password_and_update_rehashes_outdated_hash() -> None:
    password = "long-password"
    old_hasher = PasswordHash([Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1)])
    old_hash = old_hasher.hash(password)

    verified, updated_hash = verify_password_and_update(password, old_hash)

    assert verified
    assert updated_hash is not None
    assert updated_hash != old_hash
    assert verify_password(password, updated_hash)


def test_verify_password_and_update_does_not_update_current_hash() -> None:
    password = "long-password"
    hashed_password = hash_password(password)

    verified, updated_hash = verify_password_and_update(password, hashed_password)

    assert verified
    assert updated_hash is None


def test_decode_access_token_rejects_expired_token() -> None:
    token = create_access_token("user-id", expires_delta=timedelta(seconds=-1))

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_decode_access_token_rejects_tampered_token() -> None:
    token = create_access_token("user-id")
    header, payload, signature = token.split(".")
    changed_first_char = "A" if signature[0] != "A" else "B"
    tampered_token = f"{header}.{payload}.{changed_first_char}{signature[1:]}"

    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(tampered_token)


def test_decode_access_token_rejects_wrong_token_type() -> None:
    token = create_access_token("user-id")
    claims = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    claims["type"] = "refresh"
    wrong_type_token = jwt.encode(
        claims,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError, match="Invalid token type"):
        decode_access_token(wrong_type_token)


def test_decode_access_token_requires_all_claims() -> None:
    token = create_access_token("user-id")
    claims = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    del claims["iat"]
    token_without_iat = jwt.encode(
        claims,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token_without_iat)