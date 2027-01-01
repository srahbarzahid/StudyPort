"""Tests for POST /chat. They use the fake AI from conftest (fake_llm),
so they never call Groq."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.deps import get_llm
from app.main import app
from app.models import ChatMessageDB, UserDB
from app.services.chat import seconds_until_tomorrow, start_of_day
from app.services.llm import LLMBusyError, LLMError


def ask(client, question, headers=None):
    return client.post("/chat", json={"question": question}, headers=headers)


def not_set_up():
    raise LLMError("The AI is not set up on this server yet.")


def saved_messages(db_session) -> list[ChatMessageDB]:
    return list(db_session.scalars(select(ChatMessageDB).order_by(ChatMessageDB.id)))


def user_id(client, headers) -> int:
    return client.get("/auth/me", headers=headers).json()["id"]


# ---------- Answers ----------
def test_chat_returns_the_ai_answer(client, auth_headers, fake_llm):
    fake_llm.answer = "RAG means Retrieval-Augmented Generation."

    response = ask(client, "What is RAG?", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["answer"] == "RAG means Retrieval-Augmented Generation."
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


# ---------- Chat history ----------
def test_question_and_answer_are_saved(client, auth_headers, db_session, fake_llm):
    fake_llm.answer = "Mitosis is cell division."
    ask(client, "What is mitosis?", headers=auth_headers)

    [message] = saved_messages(db_session)
    assert message.user_id == user_id(client, auth_headers)
    assert message.question == "What is mitosis?"
    assert message.answer == "Mitosis is cell division."


def test_failed_answer_is_not_saved(client, auth_headers, db_session, fake_llm):
    fake_llm.error = LLMError("The AI service is not available right now.")

    assert ask(client, "What is mitosis?", headers=auth_headers).status_code == 503
    assert saved_messages(db_session) == []


def test_messages_are_deleted_with_their_user(client, auth_headers, db_session):
    ask(client, "What is mitosis?", headers=auth_headers)

    db_session.delete(db_session.get(UserDB, user_id(client, auth_headers)))
    db_session.commit()
    assert db_session.scalar(select(func.count()).select_from(ChatMessageDB)) == 0


# ---------- Daily limit ----------
def test_questions_left_counts_down(client, auth_headers, test_settings):
    test_settings.chat_daily_limit = 3

    left = [
        ask(client, "Hi", headers=auth_headers).json()["questions_left_today"]
        for _ in range(3)
    ]
    assert left == [2, 1, 0]


def test_limit_reached_returns_429_without_calling_ai(
    client, auth_headers, test_settings, fake_llm
):
    test_settings.chat_daily_limit = 2
    ask(client, "One", headers=auth_headers)
    ask(client, "Two", headers=auth_headers)

    response = ask(client, "Three", headers=auth_headers)
    assert response.status_code == 429
    assert "all 2 questions" in response.json()["detail"]
    assert 0 < int(response.headers["Retry-After"]) <= 24 * 60 * 60
    assert fake_llm.questions == ["One", "Two"]  # "Three" never reached the AI


def test_each_user_has_their_own_limit(
    client, auth_headers, auth_headers_for, test_settings
):
    test_settings.chat_daily_limit = 1
    ask(client, "Sam's question", headers=auth_headers)
    assert ask(client, "Sam again", headers=auth_headers).status_code == 429

    ana = auth_headers_for(email="ana@example.com", password="secret456")
    assert ask(client, "Ana's question", headers=ana).status_code == 200


def test_questions_from_yesterday_do_not_count(
    client, auth_headers, db_session, test_settings
):
    test_settings.chat_daily_limit = 1
    yesterday = datetime.now(UTC) - timedelta(days=1)
    db_session.add(
        ChatMessageDB(
            user_id=user_id(client, auth_headers),
            question="Old question",
            answer="Old answer",
            created_at=yesterday,
        )
    )
    db_session.commit()

    assert ask(client, "New question", headers=auth_headers).status_code == 200


# ---------- Day boundaries (pure functions, no database) ----------
def test_start_of_day_is_midnight_utc():
    now = datetime(2027, 1, 1, 15, 30, tzinfo=UTC)
    assert start_of_day(now) == datetime(2027, 1, 1, tzinfo=UTC)


def test_start_of_day_converts_other_time_zones_to_utc():
    india = timezone(timedelta(hours=5, minutes=30))
    now = datetime(2027, 1, 2, 3, 0, tzinfo=india)  # = 1 January, 21:30 UTC
    assert start_of_day(now) == datetime(2027, 1, 1, tzinfo=UTC)


def test_seconds_until_tomorrow():
    now = datetime(2027, 1, 1, 23, 59, 30, tzinfo=UTC)
    assert seconds_until_tomorrow(now) == 30
