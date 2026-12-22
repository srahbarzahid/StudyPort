from fastapi import APIRouter, HTTPException, status

from app.schemas import QuizAttempt, QuizAttemptCreate

router = APIRouter(prefix="/quiz", tags=["quiz"])


_attempts: dict[int, QuizAttempt] = {}
_next_id = 1


@router.post(
    "/attempts",
    response_model=QuizAttempt,
    status_code=status.HTTP_201_CREATED,
)
def create_attempt(body: QuizAttemptCreate) -> QuizAttempt:
    global _next_id

    # 1. Business rule: score can't be bigger than total
    if body.score > body.total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Score cannot be greater than total",
        )

    # 2. The server calculates the percentage
    percentage = round(body.score / body.total * 100, 2)

    # 3. Build the full attempt (input fields + id + percentage)
    attempt = QuizAttempt(
        id=_next_id,
        topic=body.topic,
        difficulty=body.difficulty,
        score=body.score,
        total=body.total,
        percentage=percentage,
    )

    # 4. Save it, using its id as the key
    _attempts[attempt.id] = attempt

    # 5. The next attempt gets the next number
    _next_id += 1

    # 6. Send it back
    return attempt


@router.get("/attempts/{attempt_id}", response_model=QuizAttempt)
def get_attempt(attempt_id: int) -> QuizAttempt:
    attempt = _attempts.get(attempt_id)
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found",
        )
    return attempt