"""Tests for the AI service. None of them call the real Groq API:
a fake client stands in for it (free, offline, same answer every time)."""

from types import SimpleNamespace

import groq
import httpx
import pytest
from pydantic import SecretStr

from app.services.llm import (
    SYSTEM_PROMPT,
    LLMBusyError,
    LLMClient,
    LLMError,
    create_llm_client,
)

GROQ_REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


class FakeCompletions:
    """Stands in for client.chat.completions. It remembers every call,
    then returns a ready-made answer, or raises the error it was given."""

    def __init__(self, answer="Plants turn sunlight into food.", error=None):
        self.answer = answer
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        message = SimpleNamespace(content=self.answer)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def make_llm(completions: FakeCompletions) -> LLMClient:
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return LLMClient(fake_client, model="test-model", max_tokens=100)


# ---------- Answers ----------
def test_ask_returns_the_answer():
    llm = make_llm(FakeCompletions(answer="  Plants make food from light.\n"))
    assert llm.ask("What is photosynthesis?") == "Plants make food from light."


def test_ask_sends_system_prompt_question_and_limits():
    completions = FakeCompletions()
    make_llm(completions).ask("What is DNA?")

    [call] = completions.calls
    assert call["model"] == "test-model"
    assert call["max_completion_tokens"] == 100
    assert call["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "What is DNA?"},
    ]


@pytest.mark.parametrize("answer", [None, "", "   "], ids=["none", "empty", "spaces"])
def test_empty_answer_is_an_error(answer):
    with pytest.raises(LLMError, match="empty answer"):
        make_llm(FakeCompletions(answer=answer)).ask("Hi")


# ---------- Groq errors become friendly LLMErrors ----------
def test_rate_limit_becomes_busy_message():
    error = groq.RateLimitError(
        "Rate limit reached",
        response=httpx.Response(429, request=GROQ_REQUEST),
        body=None,
    )
    with pytest.raises(LLMBusyError, match="busy"):
        make_llm(FakeCompletions(error=error)).ask("Hi")


@pytest.mark.parametrize(
    "error",
    [
        groq.APIConnectionError(request=GROQ_REQUEST),
        groq.APITimeoutError(request=GROQ_REQUEST),
        groq.AuthenticationError(
            "Invalid API key",
            response=httpx.Response(401, request=GROQ_REQUEST),
            body=None,
        ),
    ],
    ids=["no-connection", "timeout", "bad-key"],
)
def test_other_groq_errors_become_not_available(error):
    with pytest.raises(LLMError, match="not available") as excinfo:
        make_llm(FakeCompletions(error=error)).ask("Hi")
    assert not isinstance(excinfo.value, LLMBusyError)


# ---------- Building the real client ----------
def test_missing_api_key_is_an_error(test_settings):
    settings = test_settings.model_copy(update={"groq_api_key": SecretStr("")})
    with pytest.raises(LLMError, match="not set up"):
        create_llm_client(settings)


def test_client_is_built_when_key_is_set(test_settings):
    settings = test_settings.model_copy(
        update={"groq_api_key": SecretStr("gsk_fake_key_for_tests")}
    )
    assert isinstance(create_llm_client(settings), LLMClient)  # no network call


def test_api_key_is_hidden_when_settings_are_printed(test_settings):
    settings = test_settings.model_copy(
        update={"groq_api_key": SecretStr("gsk_fake_key_for_tests")}
    )
    assert "gsk_fake_key_for_tests" not in repr(settings)
    assert "gsk_fake_key_for_tests" not in str(settings.groq_api_key)
