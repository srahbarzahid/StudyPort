from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import CurrentUser, DbSession
from app.models import QuizAttemptDB, UserDB
from app.schemas import QuizAttempt, QuizAttemptCreate

router = APIRouter(prefix="/quiz", tags=["quiz"])


def get_own_attempt(db: Session, user: UserDB, attempt_id: int) -> QuizAttemptDB:
    """Load an attempt that belongs to this user, or answer 404."""
    attempt = db.scalar(
        select(QuizAttemptDB).where(
            QuizAttemptDB.id == attempt_id,
            QuizAttemptDB.user_id == user.id,
        )
    )
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found",
        )
    return attempt


@router.post(
    "/attempts",
    response_model=QuizAttempt,
    status_code=status.HTTP_201_CREATED,
)
def create_attempt(
    body: QuizAttemptCreate, db: DbSession, user: CurrentUser
) -> QuizAttemptDB:
    if body.score > body.total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Score cannot be greater than total",
        )

    attempt = QuizAttemptDB(
        user_id=user.id,  # the owner comes from the token, never from the request
        topic=body.topic,
        difficulty=body.difficulty,
        score=body.score,
        total=body.total,
        percentage=round(body.score / body.total * 100, 2),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


@router.get("/attempts", response_model=list[QuizAttempt])
def list_attempts(
    db: DbSession,
    user: CurrentUser,
    topic: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[QuizAttemptDB]:
    stmt = select(QuizAttemptDB).where(QuizAttemptDB.user_id == user.id)
    if topic is not None:
        stmt = stmt.where(func.lower(QuizAttemptDB.topic) == topic.lower())
    stmt = stmt.order_by(QuizAttemptDB.id.desc()).limit(limit)
    return list(db.scalars(stmt))


@router.get("/attempts/{attempt_id}", response_model=QuizAttempt)
def get_attempt(attempt_id: int, db: DbSession, user: CurrentUser) -> QuizAttemptDB:
    return get_own_attempt(db, user, attempt_id)


@router.delete("/attempts/{attempt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attempt(attempt_id: int, db: DbSession, user: CurrentUser) -> None:
    attempt = get_own_attempt(db, user, attempt_id)
    db.delete(attempt)
    db.commit()
