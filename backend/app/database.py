from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

# The engine: manages connections to PostgreSQL
engine = create_engine(settings.database_url, pool_pre_ping=True)

# A factory: SessionLocal() gives you a new session
SessionLocal = sessionmaker(bind=engine, autoflush=False)


# Parent class for all table models
class Base(DeclarativeBase):
    pass


# FastAPI dependency: one session per request, always closed afterwards
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
