from typing import Annotated

from fastapi import Depends, FastAPI

from app.config import Settings, get_settings
from app.routers import auth, chat, documents, quiz

app = FastAPI(title="Studyport", version="0.1.0")

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(quiz.router)
app.include_router(documents.router)


@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]):
    return {"status": "ok", "app": settings.app_name}
