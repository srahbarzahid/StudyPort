from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.deps import SettingsDep
from app.routers import auth, chat, documents, quiz
from app.services.llm import LLMBusyError, LLMError

app = FastAPI(title="Studyport", version="0.1.0")

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(quiz.router)
app.include_router(documents.router)


# ---------- AI errors, for every endpoint ----------
@app.exception_handler(LLMBusyError)
def llm_busy_handler(request: Request, exc: LLMBusyError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": str(exc)},
        headers={"Retry-After": "60"},
    )


@app.exception_handler(LLMError)
def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc)},
    )


@app.get("/health")
def health(settings: SettingsDep):
    return {"status": "ok", "app": settings.app_name}
