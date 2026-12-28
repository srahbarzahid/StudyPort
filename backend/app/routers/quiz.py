from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import QuizAttemptDB
from app.schemas import QuizAttempt, QuizAttemptCreate

router = APIRouter(prefix="/quiz", tags=["quiz"])

# Shortcut type: "a database session, provided by get_db"
DbSession: TypeAlias = Annotated[Session, Depends(get_db)]


@router.post(
    "/attempts",
    response_model=QuizAttempt,
    status_code=status.HTTP_201_CREATED,
)
def create_attempt(body: QuizAttemptCreate, db: DbSession) -> QuizAttemptDB:
    if body.score > body.total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Score cannot be greater than total",
        )

    attempt = QuizAttemptDB(
        topic=body.topic,
        difficulty=body.difficulty,
        score=body.score,
        total=body.total,
        percentage=round(body.score / body.total * 100, 2),
    )
    db.add(attempt)  # stage the new row
    db.commit()  # INSERT + COMMIT: saved for real
    db.refresh(attempt)  # reload id and created_at from PostgreSQL
    return attempt


@router.get("/attempts", response_model=list[QuizAttempt])
def list_attempts(
    db: DbSession,
    topic: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[QuizAttemptDB]:
    stmt = select(QuizAttemptDB)
    if topic is not None:
        stmt = stmt.where(func.lower(QuizAttemptDB.topic) == topic.lower())
    stmt = stmt.order_by(QuizAttemptDB.id.desc()).limit(limit)
    return list(db.scalars(stmt))


@router.get("/attempts/{attempt_id}", response_model=QuizAttempt)
def get_attempt(attempt_id: int, db: DbSession) -> QuizAttemptDB:
    attempt = db.get(QuizAttemptDB, attempt_id)
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found",
        )
    return attempt


@router.delete("/attempts/{attempt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attempt(attempt_id: int, db: DbSession) -> None:
    attempt = db.get(QuizAttemptDB, attempt_id)
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found",
        )
    db.delete(attempt)
    db.commit()
