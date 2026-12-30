from pwdlib import PasswordHash

# Argon2, with safe default settings
password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Turn a plain password into a one-way hash (for storing)."""
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Check a typed password against a stored hash (for login)."""
    return password_hash.verify(password, hashed)
