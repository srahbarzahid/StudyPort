from collections.abc import Generator

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

# The engine: manages connections to PostgreSQL
engine = create_engine(settings.database_url, pool_pre_ping=True)

# A factory: SessionLocal() gives you a new session
SessionLocal = sessionmaker(bind=engine, autoflush=False)


# How PostgreSQL constraints and indexes are named, so every name is
# predictable (Alembic needs a name to drop a constraint in a downgrade)
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# Parent class for all table models
class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# FastAPI dependency: one session per request, always closed afterwards
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
