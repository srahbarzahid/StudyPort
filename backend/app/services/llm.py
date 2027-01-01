"""Talking to the AI model (Groq).
The rest of the app only calls LLMClient.ask(), so the endpoints never
need to know which AI company is behind it.
"""

import groq
from groq import Groq

from app.config import Settings

SYSTEM_PROMPT = (
    "You are Studyport, a friendly study assistant for students. "
    "Explain things clearly and simply, using short paragraphs or lists. "
    "If you are not sure about something, say so honestly."
)


class LLMError(Exception):
    """The AI could not give an answer. The message is safe to show to users."""


class LLMBusyError(LLMError):
    """The AI is overloaded or our free quota is used up: try again later."""


class LLMClient:
    def __init__(self, client: Groq, model: str, max_tokens: int) -> None:
        self._client = client
        self._model = model
        self._max_tokens = max_tokens

    def ask(self, question: str, system_prompt: str = SYSTEM_PROMPT) -> str:
        """Send one question to the AI and return its answer as text."""
        try:
            completion = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": question},
                ],
                max_completion_tokens=self._max_tokens,
            )
        except groq.RateLimitError:
            raise LLMBusyError(
                "The AI is busy right now. Please try again in a minute."
            ) from None
        except groq.APIError as exc:
            raise LLMError("The AI service is not available right now.") from exc

        answer = completion.choices[0].message.content
        if not answer or not answer.strip():
            raise LLMError("The AI returned an empty answer. Please try again.")
        return answer.strip()


def create_llm_client(settings: Settings) -> LLMClient:
    """Build the real Groq-backed client from the settings."""
    api_key = settings.groq_api_key.get_secret_value()
    if not api_key:
        raise LLMError("The AI is not set up on this server yet.")

    client = Groq(
        api_key=api_key,
        timeout=settings.llm_timeout_seconds,
        max_retries=2,
    )
    return LLMClient(client, settings.groq_model, settings.llm_max_tokens)
