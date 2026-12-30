from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DocumentDB


@pytest.fixture
def upload(client, auth_headers, make_pdf):
    """Factory: upload a file as sam (pass headers= for someone else).
    By default it uploads a real 2-page PDF called notes.pdf."""

    def _upload(
        content=None,
        filename="notes.pdf",
        content_type="application/pdf",
        headers=None,
    ):
        if content is None:
            content = make_pdf(
                ["Cells are the basic unit of life.", "DNA stores genetic information."]
            )
        return client.post(
            "/documents",
            files={"file": (filename, content, content_type)},
            headers=headers or auth_headers,
        )

    return _upload


def stored_files(test_settings) -> list[Path]:
    """Every file currently in this test's upload folder."""
    return [path for path in test_settings.upload_dir.rglob("*") if path.is_file()]


def document_count(db_session) -> int:
    return db_session.scalar(select(func.count()).select_from(DocumentDB))


# ---------- Successful upload ----------
def test_upload_saves_document_chunks_and_file(upload, test_settings, db_session):
    response = upload()
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "notes.pdf"
    assert data["page_count"] == 2
    assert data["chunk_count"] == 2

    document = db_session.get(DocumentDB, data["id"])
    assert [chunk.page_number for chunk in document.chunks] == [1, 2]
    assert "Cells" in document.chunks[0].content

    path = test_settings.upload_dir / str(document.user_id) / document.stored_name
    assert path.read_bytes().startswith(b"%PDF")


def test_stored_name_is_random_not_the_upload_name(upload, db_session):
    data = upload(filename="notes.pdf").json()

    document = db_session.get(DocumentDB, data["id"])
    assert document.stored_name != "notes.pdf"
    assert document.stored_name.endswith(".pdf")
    assert len(document.stored_name) == 36  # 32 random hex characters + ".pdf"


def test_folders_in_filename_cannot_escape_upload_folder(upload, test_settings):
    response = upload(filename="../../evil.pdf")
    assert response.status_code == 201
    assert response.json()["filename"] == "evil.pdf"

    files = stored_files(test_settings)
    assert len(files) == 1
    assert files[0].is_relative_to(test_settings.upload_dir)


# ---------- Login required ----------
def test_upload_requires_login(client, make_pdf):
    files = {"file": ("notes.pdf", make_pdf(), "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 401


# ---------- Rejected files leave nothing behind ----------
@pytest.mark.parametrize(
    ("content", "content_type"),
    [
        (b"hello", "text/plain"),
        (b"\x89PNG not a pdf", "application/pdf"),
        (b"%PDF-1.4 not really a pdf", "application/pdf"),
    ],
    ids=["not-a-pdf-type", "fake-pdf", "broken-pdf"],
)
def test_bad_file_rejected_and_nothing_saved(
    upload, test_settings, db_session, content, content_type
):
    response = upload(content=content, content_type=content_type)
    assert response.status_code == 400
    assert stored_files(test_settings) == []
    assert document_count(db_session) == 0


def test_pdf_without_text_rejected(upload, make_pdf, test_settings):
    response = upload(content=make_pdf([""]))
    assert response.status_code == 400
    assert "No text found" in response.json()["detail"]
    assert stored_files(test_settings) == []


def test_too_large_file_rejected(upload, test_settings):
    test_settings.max_upload_mb = 1
    response = upload(content=b"%PDF" + b"x" * (1024 * 1024))
    assert response.status_code == 413
    assert stored_files(test_settings) == []


def test_file_removed_if_database_save_fails(upload, test_settings, monkeypatch):
    def broken_commit(self):
        raise RuntimeError("database is down")

    monkeypatch.setattr(Session, "commit", broken_commit)

    with pytest.raises(RuntimeError):
        upload()
    assert stored_files(test_settings) == []
