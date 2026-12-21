"""Argon2id password hashing and a pragmatic password policy (NIST 800-63B style:
length over composition rules, plus a small blocklist)."""

from __future__ import annotations

from typing import Final

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_HASHER: Final = PasswordHasher()  # argon2id, library defaults track OWASP guidance

MIN_LENGTH: Final = 10
MAX_LENGTH: Final = 128
_BLOCKLIST: Final = frozenset(
    {"password12", "1234567890", "qwertyuiop", "iloveyou12", "twiggygenie", "password123"}
)


def password_problems(password: str, *, email: str | None = None) -> list[str]:
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        problems.append(f"Use at most {MAX_LENGTH} characters.")
    lowered = password.lower()
    if lowered in _BLOCKLIST or len(set(password)) < 4:
        problems.append("That password is too easy to guess.")
    if email and email.split("@", 1)[0].lower() in lowered and len(email.split("@", 1)[0]) >= 4:
        problems.append("Don't include your email name in the password.")
    return problems


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _HASHER.check_needs_rehash(password_hash)


# Verified against when the email doesn't exist, so login timing doesn't leak accounts.
DUMMY_HASH: Final = _HASHER.hash("timing-equalizer-not-a-real-password")
