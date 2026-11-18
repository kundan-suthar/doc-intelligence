from pwdlib import PasswordHash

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