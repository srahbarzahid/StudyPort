from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status

from app.deps import CurrentUser, DbSession, LLMDep, SettingsDep
from app.models import ChatMessageDB
from app.schemas import ChatRequest, ChatResponse
from app.services.chat import questions_asked_today, seconds_until_tomorrow

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
    llm: LLMDep,
) -> ChatResponse:
    # 1. Check the daily limit BEFORE calling the AI, so no quota is spent
    now = datetime.now(UTC)
    limit = settings.chat_daily_limit
    used = questions_asked_today(db, user.id, now)
    if used >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"You have used all {limit} questions for today. "
            "Please come back tomorrow.",
            headers={"Retry-After": str(seconds_until_tomorrow(now))},
        )

    # 2. Ask the AI (if it fails, nothing is saved and it doesn't count)
    answer = llm.ask(body.question)

    # 3. Save the question and answer: this is the chat history and the counter
    db.add(ChatMessageDB(user_id=user.id, question=body.question, answer=answer))
    db.commit()

    return ChatResponse(answer=answer, questions_left_today=limit - used - 1)
