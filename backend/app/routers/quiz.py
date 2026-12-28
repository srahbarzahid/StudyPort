from fastapi import APIRouter, HTTPException, status

from app.schemas import QuizAttempt, QuizAttemptCreate

router = APIRouter(prefix="/quiz", tags=["quiz"])

# Temporary storage in memory. M2 replaces this with a database.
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

    # 2. The server calculates the percentage (never trust the client)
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


@router.get("/attempts", response_model=list[QuizAttempt])
def list_attempts(topic: str | None = None, limit: int = 20) -> list[QuizAttempt]:
    # 1. All attempts, newest first (highest id first)
    results = sorted(_attempts.values(), key=lambda a: a.id, reverse=True)

    # 2. If a topic was given, keep only matching ones (ignore upper/lower case)
    if topic is not None:
        results = [a for a in results if a.topic.lower() == topic.lower()]

    # 3. Return at most `limit` items
    return results[:limit]


@router.get("/attempts/{attempt_id}", response_model=QuizAttempt)
def get_attempt(attempt_id: int) -> QuizAttempt:
    attempt = _attempts.get(attempt_id)
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found",
        )
    return attempt


@router.delete("/attempts/{attempt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attempt(attempt_id: int) -> None:
    if attempt_id not in _attempts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz attempt not found",
        )
    del _attempts[attempt_id]
