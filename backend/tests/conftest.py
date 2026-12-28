import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app import models  # noqa: F401  (registers the tables on Base)
from app.config import get_settings
from app.database import Base, get_db
from app.main import app

settings = get_settings()

# Safety check 1: the test database URL must exist
if not settings.test_database_url:
    raise RuntimeError("TEST_DATABASE_URL is missing in .env")

# Safety check 2: never run tests on a database that isn't a test database
test_db_name = make_url(settings.test_database_url).database
if not test_db_name or not test_db_name.endswith("_test"):
    raise RuntimeError(
        f"Refusing to run tests on database '{test_db_name}': "
        "the test database name must end with '_test'"
    )

test_engine = create_engine(settings.test_database_url)
TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# Every endpoint that asks for get_db gets the TEST database instead
app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="session", autouse=True)
def create_test_tables():
    """Once per test run: build fresh tables, remove them at the end."""
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield
    Base.metadata.drop_all(test_engine)


@pytest.fixture(autouse=True)
def clean_tables():
    """Before every test: empty all tables and restart ids at 1."""
    table_names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {table_names} RESTART IDENTITY CASCADE"))
