"""Password hashing and session tokens.

Implemented on the standard library (PBKDF2-HMAC-SHA256) rather than pulling in
passlib/bcrypt: it is a prototype-appropriate dependency trade, and PBKDF2 with
a high iteration count and a per-user salt is a legitimate choice.

Two rules worth stating explicitly:

* A password is never stored, logged, or returned - only its derived hash.
* A session token is never stored either. The database keeps a SHA-256 digest,
  so a leaked table cannot be replayed as a valid session.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from .config import get_settings

HASH_SCHEME = "pbkdf2_sha256"
SALT_BYTES = 16
TOKEN_BYTES = 32


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def hash_password(password: str, iterations: int | None = None) -> str:
    """Derive a storable hash. Format: scheme$iterations$salt_hex$hash_hex."""
    if iterations is None:
        iterations = get_settings().auth_pbkdf2_iterations
    salt = secrets.token_bytes(SALT_BYTES)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{HASH_SCHEME}${iterations}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification. False for any malformed stored value."""
    try:
        scheme, iterations_raw, salt_hex, hash_hex = stored.split("$")
        if scheme != HASH_SCHEME:
            return False
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations_raw),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derived.hex(), hash_hex)


def password_problem(password: str) -> str | None:
    """Return why a password is unacceptable, or None when it is fine."""
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password) > 200:
        return "Password must be under 200 characters."
    if password.strip() != password:
        return "Password cannot start or end with a space."
    return None


# ---------------------------------------------------------------------------
# Session tokens
# ---------------------------------------------------------------------------


def new_session_token() -> tuple[str, str]:
    """Return (token_for_the_client, digest_to_store)."""
    token = secrets.token_urlsafe(TOKEN_BYTES)
    return token, token_digest(token)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def session_expiry() -> datetime:
    settings = get_settings()
    return datetime.utcnow() + timedelta(days=settings.auth_session_days)


def normalise_username(name: str) -> str:
    """Usernames are matched case-insensitively and without surrounding space."""
    return name.strip().lower()
