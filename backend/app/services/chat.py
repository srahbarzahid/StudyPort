"""The daily question limit. A "day" runs from midnight to midnight UTC."""

import math
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ChatMessageDB


def start_of_day(now: datetime) -> datetime:
    """Midnight UTC at the start of the day that contains `now`."""
    return datetime.combine(now.astimezone(UTC).date(), time.min, tzinfo=UTC)


def seconds_until_tomorrow(now: datetime) -> int:
    """How long until the limit resets (for the Retry-After header)."""
    tomorrow = start_of_day(now) + timedelta(days=1)
    return math.ceil((tomorrow - now).total_seconds())


def questions_asked_today(db: Session, user_id: int, now: datetime) -> int:
    stmt = (
        select(func.count())
        .select_from(ChatMessageDB)
        .where(
            ChatMessageDB.user_id == user_id,
            ChatMessageDB.created_at >= start_of_day(now),
        )
    )
    return db.scalar(stmt) or 0
