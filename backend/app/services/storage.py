import secrets
from pathlib import Path


def new_stored_name() -> str:
    """A random, unguessable file name, e.g. '9f86d081884c7d65...e2.pdf'."""
    return f"{secrets.token_hex(16)}.pdf"


def file_path(upload_dir: Path, user_id: int, stored_name: str) -> Path:
    """Where a user's file lives: <upload_dir>/<user_id>/<stored_name>."""
    return upload_dir / str(user_id) / stored_name


def save_file(upload_dir: Path, user_id: int, stored_name: str, data: bytes) -> Path:
    """Write the bytes to disk (creating the user's folder) and return the path."""
    path = file_path(upload_dir, user_id, stored_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def delete_file(upload_dir: Path, user_id: int, stored_name: str) -> None:
    """Remove a stored file. A file that is already gone is not an error."""
    file_path(upload_dir, user_id, stored_name).unlink(missing_ok=True)
