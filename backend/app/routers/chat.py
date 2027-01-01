from fastapi import APIRouter

from app.deps import CurrentUser, LLMDep
from app.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(body: ChatRequest, user: CurrentUser, llm: LLMDep) -> ChatResponse:
    # user: only logged-in users can spend our AI quota.
    # A plain "def", because llm.ask() waits for Groq (FastAPI runs it in a thread).
    answer = llm.ask(body.question)
    return ChatResponse(answer=answer)
