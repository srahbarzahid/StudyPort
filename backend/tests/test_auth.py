from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models import UserDB
from app.security import create_access_token, decode_access_token, verify_password


def test_register_success_hides_password(register_user):
    response = register_user()
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 1
    assert data["email"] == "sam@example.com"
    assert "password" not in data
    assert "hashed_password" not in data


def test_register_stores_hashed_password(register_user, db_session):
    register_user(password="secret123")

    user = db_session.scalar(select(UserDB).where(UserDB.email == "sam@example.com"))
    assert user is not None
    assert user.hashed_password != "secret123"  # never plain text
    assert user.hashed_password.startswith("$argon2id$")
    assert verify_password("secret123", user.hashed_password)


def test_register_stores_lowercase_email(register_user):
    response = register_user(email="Sam@Example.com")
    assert response.status_code == 201
    assert response.json()["email"] == "sam@example.com"


def test_register_duplicate_email_rejected(register_user):
    register_user()
    response = register_user()
    assert response.status_code == 409


def test_register_email_is_case_insensitive(register_user):
    register_user(email="sam@example.com")
    response = register_user(email="SAM@Example.com")
    assert response.status_code == 409


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("not-an-email", "secret123"),
        ("sam@", "secret123"),
        ("sam@example.com", "short"),
        ("sam@example.com", "x" * 129),
    ],
    ids=["no-at-sign", "no-domain", "password-too-short", "password-too-long"],
)
def test_register_invalid_input_rejected(register_user, email, password):
    response = register_user(email=email, password=password)
    assert response.status_code == 422


# ---------- Login ----------
def test_login_success_returns_valid_token(register_user, login_user):
    user_id = register_user().json()["id"]

    response = login_user()
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert decode_access_token(data["access_token"]) == user_id


def test_login_email_is_case_insensitive(register_user, login_user):
    register_user(email="sam@example.com")
    response = login_user(email="SAM@Example.com")
    assert response.status_code == 200


def test_login_wrong_password_rejected(register_user, login_user):
    register_user()
    response = login_user(password="wrong-password")
    assert response.status_code == 401


def test_login_unknown_email_gives_same_error_as_wrong_password(
    register_user, login_user
):
    register_user()
    wrong_password = login_user(password="wrong-password")
    unknown_email = login_user(email="nobody@example.com")

    assert unknown_email.status_code == 401
    assert unknown_email.json() == wrong_password.json()


# ---------- Current user (/auth/me) ----------
def test_me_returns_logged_in_user(client, auth_headers):
    response = client.get("/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "sam@example.com"
    assert "hashed_password" not in data


def test_me_without_token_rejected(client):
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_me_with_fake_token_rejected(client):
    response = client.get("/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert response.status_code == 401


def test_me_with_expired_token_rejected(client, register_user):
    user_id = register_user().json()["id"]
    settings = get_settings()
    expired_token = jwt.encode(
        {"sub": str(user_id), "exp": datetime.now(UTC) - timedelta(minutes=1)},
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert response.status_code == 401


def test_me_with_token_for_missing_user_rejected(client):
    token = create_access_token(999)  # correctly signed, but no user 999
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
