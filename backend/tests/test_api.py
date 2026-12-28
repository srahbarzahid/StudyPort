import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import quiz

client = TestClient(app)


# ---------- Fixture: start every test with empty quiz storage ----------
@pytest.fixture(autouse=True)
def reset_quiz_storage():
    quiz._attempts.clear()
    quiz._next_id = 1


def make_attempt(topic="Python", difficulty="easy", score=3, total=4):
    """Helper: create a quiz attempt and return the response."""
    return client.post(
        "/quiz/attempts",
        json={"topic": topic, "difficulty": difficulty, "score": score, "total": total},
    )


# ---------- Health ----------
def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ---------- Chat ----------
def test_chat_echo():
    response = client.post("/chat", json={"question": "What is RAG?"})
    assert response.status_code == 200
    assert "What is RAG?" in response.json()["answer"]


def test_chat_empty_question_rejected():
    response = client.post("/chat", json={"question": ""})
    assert response.status_code == 422


# ---------- Quiz attempts ----------
def test_create_attempt_calculates_percentage():
    response = make_attempt(score=3, total=4)
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 1
    assert data["percentage"] == 75.0


def test_score_greater_than_total_rejected():
    response = make_attempt(score=9, total=5)
    assert response.status_code == 400


def test_invalid_difficulty_rejected():
    response = make_attempt(difficulty="super")
    assert response.status_code == 422


def test_total_zero_rejected():
    response = make_attempt(score=0, total=0)
    assert response.status_code == 422


def test_get_missing_attempt_returns_404():
    response = client.get("/quiz/attempts/999")
    assert response.status_code == 404


def test_list_newest_first_and_filter_by_topic():
    make_attempt(topic="Python")
    make_attempt(topic="Networks")
    make_attempt(topic="python")

    all_items = client.get("/quiz/attempts").json()
    assert [a["id"] for a in all_items] == [3, 2, 1]

    python_items = client.get("/quiz/attempts", params={"topic": "PYTHON"}).json()
    assert [a["id"] for a in python_items] == [3, 1]


def test_list_limit():
    make_attempt()
    make_attempt()
    items = client.get("/quiz/attempts", params={"limit": 1}).json()
    assert len(items) == 1


def test_delete_attempt():
    attempt_id = make_attempt().json()["id"]

    response = client.delete(f"/quiz/attempts/{attempt_id}")
    assert response.status_code == 204

    response = client.get(f"/quiz/attempts/{attempt_id}")
    assert response.status_code == 404


def test_delete_missing_attempt_returns_404():
    response = client.delete("/quiz/attempts/999")
    assert response.status_code == 404


# ---------- Documents ----------
def test_upload_valid_pdf():
    files = {"file": ("notes.pdf", b"%PDF-1.4 fake test content", "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 200
    assert response.json()["status"] == "validated"


def test_upload_non_pdf_rejected():
    files = {"file": ("notes.txt", b"hello", "text/plain")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400


def test_upload_fake_pdf_rejected():
    files = {"file": ("fake.pdf", b"\x89PNG not a pdf", "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400
