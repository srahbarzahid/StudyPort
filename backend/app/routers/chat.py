from fastapi import APIRouter

from app.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(body: ChatRequest) -> ChatResponse:
    # M5 will replace this with a real AI answer
    return ChatResponse(answer=f"You asked: {body.question}")
