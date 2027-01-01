"""Tests for POST /chat. They use the fake AI from conftest (fake_llm),
so they never call Groq."""

import pytest

from app.deps import get_llm
from app.main import app
from app.services.llm import LLMBusyError, LLMError


def ask(client, question, headers=None):
    return client.post("/chat", json={"question": question}, headers=headers)


def not_set_up():
    raise LLMError("The AI is not set up on this server yet.")


# ---------- Answers ----------
def test_chat_returns_the_ai_answer(client, auth_headers, fake_llm):
    fake_llm.answer = "RAG means Retrieval-Augmented Generation."

    response = ask(client, "What is RAG?", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"answer": "RAG means Retrieval-Augmented Generation."}
    assert fake_llm.questions == ["What is RAG?"]


@pytest.mark.parametrize("question", ["", "x" * 2001], ids=["empty", "too-long"])
def test_invalid_question_rejected_before_calling_ai(
    client, auth_headers, fake_llm, question
):
    response = ask(client, question, headers=auth_headers)
    assert response.status_code == 422
    assert fake_llm.questions == []


# ---------- Login ----------
def test_chat_requires_login(client, fake_llm):
    response = ask(client, "What is RAG?")
    assert response.status_code == 401
    assert fake_llm.questions == []  # no quota spent on strangers


def test_login_is_checked_before_the_ai(client, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_llm, not_set_up)
    response = ask(client, "What is RAG?")
    assert response.status_code == 401


# ---------- AI problems become clear HTTP errors ----------
def test_busy_ai_returns_429_with_retry_after(client, auth_headers, fake_llm):
    fake_llm.error = LLMBusyError("The AI is busy right now. Please try again later.")

    response = ask(client, "What is RAG?", headers=auth_headers)
    assert response.status_code == 429
    assert (
        response.json()["detail"] == "The AI is busy right now. Please try again later."
    )
    assert response.headers["Retry-After"] == "60"


def test_unavailable_ai_returns_503(client, auth_headers, fake_llm):
    fake_llm.error = LLMError("The AI service is not available right now.")

    response = ask(client, "What is RAG?", headers=auth_headers)
    assert response.status_code == 503
    assert response.json()["detail"] == "The AI service is not available right now."


def test_ai_not_set_up_returns_503(client, auth_headers, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_llm, not_set_up)

    response = ask(client, "What is RAG?", headers=auth_headers)
    assert response.status_code == 503
    assert "not set up" in response.json()["detail"]
