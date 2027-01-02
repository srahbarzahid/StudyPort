import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

import chromadb
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from httpx import Response
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app import models  # noqa: F401  (registers the tables on Base)
from app.config import Settings, get_settings
from app.database import Base, get_db
from app.deps import get_llm, get_vector_store
from app.main import app
from app.services.embeddings import Embedder
from app.services.vector_store import VectorStore, open_collection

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


# ---------- Database setup ----------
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


@pytest.fixture(autouse=True)
def test_settings(tmp_path) -> Iterator[Settings]:
    """Every test gets its own empty upload folder, never the real data/ folder."""
    test_settings = settings.model_copy(update={"upload_dir": tmp_path / "uploads"})
    app.dependency_overrides[get_settings] = lambda: test_settings
    yield test_settings
    app.dependency_overrides.pop(get_settings, None)


# ---------- Shared fixtures (usable in every test file) ----------
@pytest.fixture
def client() -> Iterator[TestClient]:
    """An HTTP client for the app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session() -> Iterator[Session]:
    """A session on the test database, to check what was really stored."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def register_user(client: TestClient) -> Callable[..., Response]:
    """Factory: call register_user() to create a valid user.
    Override only what a test cares about, e.g. register_user(password="short")."""

    def _register(
        email: str = "sam@example.com", password: str = "secret123"
    ) -> Response:
        return client.post(
            "/auth/register", json={"email": email, "password": password}
        )

    return _register


@pytest.fixture
def login_user(client: TestClient) -> Callable[..., Response]:
    """Factory: call login_user() to log in as the default test user."""

    def _login(email: str = "sam@example.com", password: str = "secret123") -> Response:
        return client.post(
            "/auth/login", data={"username": email, "password": password}
        )

    return _login


@pytest.fixture
def auth_headers_for(register_user, login_user) -> Callable[..., dict[str, str]]:
    """Factory: register + log in any user, return headers with their token."""

    def _headers(
        email: str = "sam@example.com", password: str = "secret123"
    ) -> dict[str, str]:
        register_user(email=email, password=password)
        token = login_user(email=email, password=password).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _headers


@pytest.fixture
def auth_headers(auth_headers_for) -> dict[str, str]:
    """Headers for the default user (sam)."""
    return auth_headers_for()


@pytest.fixture
def make_pdf() -> Callable[..., bytes]:
    """Factory: make_pdf(["page 1 text", "page 2 text"]) returns real PDF bytes."""

    def _make(pages: list[str] | None = None) -> bytes:
        pdf = FPDF()
        pdf.set_font("Helvetica", size=12)
        for page_text in pages if pages is not None else ["Hello from page one"]:
            pdf.add_page()
            pdf.multi_cell(w=0, text=page_text)
        return bytes(pdf.output())

    return _make


@pytest.fixture
def count_queries() -> Callable[[], AbstractContextManager[list[str]]]:
    """Use `with count_queries() as queries:` to collect every SQL statement
    the test database runs inside the block."""

    @contextmanager
    def _count() -> Iterator[list[str]]:
        queries: list[str] = []

        def record(conn, cursor, statement, *args) -> None:
            queries.append(statement)

        event.listen(test_engine, "before_cursor_execute", record)
        try:
            yield queries
        finally:
            event.remove(test_engine, "before_cursor_execute", record)

    return _count


class FakeLLM:
    """Stands in for the real AI in tests: no internet, no cost, no surprises.
    Set .answer to choose the reply, or .error to make it fail."""

    def __init__(self) -> None:
        self.answer = "This is a fake AI answer."
        self.error: Exception | None = None
        self.questions: list[str] = []

    def ask(self, question: str, system_prompt: str | None = None) -> str:
        self.questions.append(question)
        if self.error is not None:
            raise self.error
        return self.answer


@pytest.fixture(autouse=True)
def fake_llm() -> Iterator[FakeLLM]:
    """Every test uses the fake AI, so no test can ever call Groq by accident."""
    fake = FakeLLM()
    app.dependency_overrides[get_llm] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm, None)


def fake_embed(texts: list[str]) -> list[list[float]]:
    """A tiny fake embedding model: instant, and the same text always
    gives the same numbers. (The real model is tested in test_embeddings.)"""
    return [[float(len(text)), float(sum(map(ord, text)) % 101), 1.0] for text in texts]


@pytest.fixture(autouse=True)
def vector_store() -> Iterator[VectorStore]:
    """Every test gets its own empty ChromaDB collection, kept in memory
    (never the real data/chroma folder), with the fake embedding model."""
    client = chromadb.EphemeralClient()
    name = f"test-{uuid.uuid4().hex}"
    store = VectorStore(open_collection(client, name), Embedder(fake_embed))
    app.dependency_overrides[get_vector_store] = lambda: store
    yield store
    app.dependency_overrides.pop(get_vector_store, None)
    client.delete_collection(name)
