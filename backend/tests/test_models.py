import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import DocumentChunkDB, DocumentDB, UserDB


@pytest.fixture
def user(db_session) -> UserDB:
    """A user saved straight into the test database."""
    user = UserDB(email="sam@example.com", hashed_password="not-a-real-hash")
    db_session.add(user)
    db_session.commit()
    return user


def make_document(user: UserDB, chunk_texts: list[str]) -> DocumentDB:
    """A document with one chunk per text, all on page 1."""
    return DocumentDB(
        user_id=user.id,
        filename="notes.pdf",
        stored_name=f"{len(chunk_texts)}-chunks.pdf",
        size_bytes=1234,
        page_count=1,
        chunk_count=len(chunk_texts),
        chunks=[
            DocumentChunkDB(chunk_index=i, page_number=1, content=text)
            for i, text in enumerate(chunk_texts)
        ],
    )


def count(db_session, model) -> int:
    return db_session.scalar(select(func.count()).select_from(model))


def test_document_saves_its_chunks_in_order(db_session, user):
    db_session.add(make_document(user, ["first", "second", "third"]))
    db_session.commit()

    document = db_session.scalar(select(DocumentDB))
    assert [chunk.content for chunk in document.chunks] == ["first", "second", "third"]
    assert document.chunks[0].document is document


def test_deleting_document_deletes_its_chunks(db_session, user):
    document = make_document(user, ["a", "b"])
    db_session.add(document)
    db_session.commit()

    db_session.delete(document)
    db_session.commit()

    assert count(db_session, DocumentChunkDB) == 0


def test_deleting_user_deletes_documents_and_chunks(db_session, user):
    db_session.add(make_document(user, ["a", "b"]))
    db_session.commit()

    db_session.delete(user)
    db_session.commit()

    assert count(db_session, DocumentDB) == 0
    assert count(db_session, DocumentChunkDB) == 0


def test_chunk_index_is_unique_per_document(db_session, user):
    document = make_document(user, ["a"])
    db_session.add(document)
    db_session.commit()

    db_session.add(
        DocumentChunkDB(
            document_id=document.id, chunk_index=0, page_number=1, content="dup"
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
