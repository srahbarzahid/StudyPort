import pytest
from sqlalchemy import func, select

from app.models import QuizAttemptDB, UserDB


@pytest.fixture
def create_attempt(client, auth_headers):
    """Factory: create a quiz attempt. By default as sam; pass headers= for others."""

    def _create(topic="Python", difficulty="easy", score=3, total=4, headers=None):
        return client.post(
            "/quiz/attempts",
            json={
                "topic": topic,
                "difficulty": difficulty,
                "score": score,
                "total": total,
            },
            headers=headers or auth_headers,
        )

    return _create


# ---------- Creating ----------
def test_create_attempt_calculates_percentage(create_attempt):
    response = create_attempt(score=3, total=4)
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 1
    assert data["percentage"] == 75.0


def test_score_greater_than_total_rejected(create_attempt):
    response = create_attempt(score=9, total=5)
    assert response.status_code == 400


@pytest.mark.parametrize(
    ("difficulty", "score", "total"),
    [
        ("super", 3, 4),
        ("easy", 0, 0),
        ("easy", -1, 4),
        ("easy", 3, 51),
    ],
    ids=["bad-difficulty", "total-zero", "negative-score", "total-too-big"],
)
def test_invalid_attempt_rejected(create_attempt, difficulty, score, total):
    response = create_attempt(difficulty=difficulty, score=score, total=total)
    assert response.status_code == 422


# ---------- Reading and deleting ----------
def test_get_missing_attempt_returns_404(client, auth_headers):
    response = client.get("/quiz/attempts/999", headers=auth_headers)
    assert response.status_code == 404


def test_list_newest_first_and_filter_by_topic(client, auth_headers, create_attempt):
    create_attempt(topic="Python")
    create_attempt(topic="Networks")
    create_attempt(topic="python")

    all_items = client.get("/quiz/attempts", headers=auth_headers).json()
    assert [a["id"] for a in all_items] == [3, 2, 1]

    python_items = client.get(
        "/quiz/attempts", params={"topic": "PYTHON"}, headers=auth_headers
    ).json()
    assert [a["id"] for a in python_items] == [3, 1]


def test_list_limit(client, auth_headers, create_attempt):
    create_attempt()
    create_attempt()
    items = client.get(
        "/quiz/attempts", params={"limit": 1}, headers=auth_headers
    ).json()
    assert len(items) == 1


def test_delete_attempt(client, auth_headers, create_attempt):
    attempt_id = create_attempt().json()["id"]

    response = client.delete(f"/quiz/attempts/{attempt_id}", headers=auth_headers)
    assert response.status_code == 204

    response = client.get(f"/quiz/attempts/{attempt_id}", headers=auth_headers)
    assert response.status_code == 404


def test_delete_missing_attempt_returns_404(client, auth_headers):
    response = client.delete("/quiz/attempts/999", headers=auth_headers)
    assert response.status_code == 404


# ---------- Login required ----------
@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("POST", "/quiz/attempts"),
        ("GET", "/quiz/attempts"),
        ("GET", "/quiz/attempts/1"),
        ("DELETE", "/quiz/attempts/1"),
    ],
)
def test_quiz_endpoints_require_login(client, method, url):
    body = {"topic": "Python", "difficulty": "easy", "score": 3, "total": 4}
    response = client.request(method, url, json=body if method == "POST" else None)
    assert response.status_code == 401


# ---------- Privacy between users ----------
def test_users_only_see_their_own_attempts(
    client, auth_headers, auth_headers_for, create_attempt
):
    create_attempt(topic="Python")  # sam's
    ana = auth_headers_for(email="ana@example.com", password="secret456")
    create_attempt(topic="SQL", headers=ana)  # ana's

    sam_items = client.get("/quiz/attempts", headers=auth_headers).json()
    ana_items = client.get("/quiz/attempts", headers=ana).json()

    assert [a["topic"] for a in sam_items] == ["Python"]
    assert [a["topic"] for a in ana_items] == ["SQL"]


def test_user_cannot_read_or_delete_others_attempt(
    client, auth_headers, auth_headers_for, create_attempt
):
    sam_attempt_id = create_attempt().json()["id"]
    ana = auth_headers_for(email="ana@example.com", password="secret456")

    response = client.get(f"/quiz/attempts/{sam_attempt_id}", headers=ana)
    assert response.status_code == 404
    response = client.delete(f"/quiz/attempts/{sam_attempt_id}", headers=ana)
    assert response.status_code == 404

    # sam's attempt is untouched
    response = client.get(f"/quiz/attempts/{sam_attempt_id}", headers=auth_headers)
    assert response.status_code == 200


# ---------- Database rule ----------
def test_deleting_user_deletes_their_attempts(create_attempt, db_session):
    create_attempt()
    create_attempt()

    user = db_session.scalar(select(UserDB).where(UserDB.email == "sam@example.com"))
    db_session.delete(user)
    db_session.commit()

    remaining = db_session.scalar(select(func.count()).select_from(QuizAttemptDB))
    assert remaining == 0
