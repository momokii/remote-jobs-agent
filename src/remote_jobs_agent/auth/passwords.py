"""Argon2id password hashing and policy."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from remote_jobs_agent.errors import ValidationError

_DUMMY_HASH: str | None = None

_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256


def validate_password_policy(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError("password must be at least 12 characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationError("password must be at most 256 characters")
    if not password.strip():
        raise ValidationError("password must not be blank")


def hash_password(password: str) -> str:
    validate_password_policy(password)
    return _HASHER.hash(password)


def verify_password(password: str, encoded_hash: str) -> bool:
    if not isinstance(password, str) or not isinstance(encoded_hash, str):
        return False
    try:
        return _HASHER.verify(encoded_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def verify_dummy_password(password: str) -> None:
    """Run an Argon2 verification for unknown/disabled accounts (timing uniformity)."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = _HASHER.hash("rja-dummy-account-password-not-a-real-credential")
    verify_password(password, _DUMMY_HASH)
