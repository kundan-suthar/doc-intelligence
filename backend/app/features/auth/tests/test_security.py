from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.security import (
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