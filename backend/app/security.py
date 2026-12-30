from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings

# Argon2, with safe default settings
password_hash = PasswordHash.recommended()


# ---------- Passwords ----------
def hash_password(password: str) -> str:
    """Turn a plain password into a one-way hash (for storing)."""
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Check a typed password against a stored hash (for login)."""
    return password_hash.verify(password, hashed)


# ---------- Tokens (JWT) ----------
def create_access_token(user_id: int) -> str:
    """Make a signed token that says 'this is user <id>' until it expires."""
    settings = get_settings()
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    """Return the user id inside a valid token, or None if the token is bad."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub"]},
        )
        return int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
