from pathlib import Path

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import DocumentChunkDB, DocumentDB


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


def chunk_count(db_session) -> int:
    return db_session.scalar(select(func.count()).select_from(DocumentChunkDB))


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


def test_file_and_vectors_removed_if_database_save_fails(
    upload, test_settings, vector_store, monkeypatch
):
    def broken_commit(self):
        raise RuntimeError("database is down")

    monkeypatch.setattr(Session, "commit", broken_commit)

    with pytest.raises(RuntimeError):
        upload()
    assert stored_files(test_settings) == []
    assert vector_store.collection.count() == 0


# ---------- Search vectors (ChromaDB) ----------
def test_upload_stores_a_vector_for_every_chunk(upload, vector_store):
    data = upload().json()

    assert vector_store.count(data["id"]) == data["chunk_count"] == 2
    stored = vector_store.collection.get(where={"document_id": data["id"]})
    assert sorted(m["page_number"] for m in stored["metadatas"]) == [1, 2]
    assert {m["user_id"] for m in stored["metadatas"]} == {1}


def test_nothing_saved_if_storing_vectors_fails(
    upload, test_settings, db_session, vector_store, monkeypatch
):
    def broken_add_chunks(*args, **kwargs):
        raise RuntimeError("vector store is down")

    monkeypatch.setattr(vector_store, "add_chunks", broken_add_chunks)

    with pytest.raises(RuntimeError):
        upload()
    assert document_count(db_session) == 0
    assert stored_files(test_settings) == []


# ---------- Listing ----------
def test_list_shows_own_documents_newest_first(client, auth_headers, upload):
    upload(filename="first.pdf")
    upload(filename="second.pdf")

    response = client.get("/documents", headers=auth_headers)
    assert response.status_code == 200
    assert [d["filename"] for d in response.json()] == ["second.pdf", "first.pdf"]


def test_list_limit(client, auth_headers, upload):
    upload()
    upload()
    response = client.get("/documents", params={"limit": 1}, headers=auth_headers)
    assert len(response.json()) == 1


def test_list_uses_same_number_of_queries_for_many_documents(
    client, auth_headers, upload, count_queries
):
    upload()
    with count_queries() as one_document:
        client.get("/documents", headers=auth_headers)

    for _ in range(4):
        upload()
    with count_queries() as five_documents:
        response = client.get("/documents", headers=auth_headers)

    assert len(response.json()) == 5
    assert len(five_documents) == len(one_document)  # no N+1 queries


# ---------- Searching by meaning ----------
def search(client, headers, **params):
    return client.get("/documents/search", params=params, headers=headers)


def test_search_finds_the_closest_chunk_with_page_and_filename(
    client, auth_headers, upload
):
    document_id = upload().json()["id"]

    response = search(client, auth_headers, q="DNA stores genetic information.")
    assert response.status_code == 200  # not read as document id "search"
    best = response.json()[0]
    assert best["document_id"] == document_id
    assert best["filename"] == "notes.pdf"
    assert best["page_number"] == 2
    assert "DNA" in best["content"]
    assert best["score"] == pytest.approx(1.0)


def test_search_results_are_best_first_and_limited(client, auth_headers, upload):
    upload()

    results = search(client, auth_headers, q="Cells", limit=2).json()
    scores = [result["score"] for result in results]
    assert scores == sorted(scores, reverse=True)

    assert len(search(client, auth_headers, q="Cells", limit=1).json()) == 1


def test_search_with_no_documents_finds_nothing(client, auth_headers):
    assert search(client, auth_headers, q="Cells").json() == []


def test_search_only_looks_in_your_own_documents(
    client, auth_headers, auth_headers_for, upload, make_pdf
):
    upload(filename="sams.pdf")
    ana = auth_headers_for(email="ana@example.com", password="secret456")
    upload(
        content=make_pdf(["Rivers flow to the sea."]), filename="anas.pdf", headers=ana
    )

    # Ana searches for the exact words in Sam's PDF
    results = search(client, ana, q="DNA stores genetic information.").json()
    assert {result["filename"] for result in results} == {"anas.pdf"}


def test_search_in_one_document(client, auth_headers, upload):
    first_id = upload(filename="first.pdf").json()["id"]
    upload(filename="second.pdf")

    results = search(client, auth_headers, q="Cells", document_id=first_id).json()
    assert results
    assert {result["document_id"] for result in results} == {first_id}


def test_search_in_someone_elses_document_returns_404(
    client, auth_headers, auth_headers_for, upload
):
    sam_document_id = upload().json()["id"]
    ana = auth_headers_for(email="ana@example.com", password="secret456")

    response = search(client, ana, q="Cells", document_id=sam_document_id)
    assert response.status_code == 404


def test_search_skips_vectors_whose_document_is_gone(
    client, auth_headers, upload, db_session
):
    upload()
    # Remove the rows but not the vectors, like a crash halfway through a delete
    db_session.execute(delete(DocumentDB))
    db_session.commit()

    assert search(client, auth_headers, q="Cells").json() == []


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": ""},
        {"q": "x" * 501},
        {"q": "Cells", "limit": 0},
        {"q": "Cells", "limit": 21},
    ],
    ids=["no-question", "empty", "too-long", "limit-0", "limit-21"],
)
def test_search_rejects_bad_input(client, auth_headers, params):
    assert search(client, auth_headers, **params).status_code == 422


# ---------- Viewing ----------
def test_get_own_document(client, auth_headers, upload):
    document_id = upload().json()["id"]

    response = client.get(f"/documents/{document_id}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["page_count"] == 2


def test_get_missing_document_returns_404(client, auth_headers):
    response = client.get("/documents/999", headers=auth_headers)
    assert response.status_code == 404


def test_chunks_are_in_reading_order_with_page_numbers(client, auth_headers, upload):
    document_id = upload().json()["id"]

    response = client.get(f"/documents/{document_id}/chunks", headers=auth_headers)
    assert response.status_code == 200
    chunks = response.json()
    assert [c["chunk_index"] for c in chunks] == [0, 1]
    assert [c["page_number"] for c in chunks] == [1, 2]
    assert "Cells" in chunks[0]["content"]


def test_chunks_pagination(client, auth_headers, upload, make_pdf):
    pdf = make_pdf([f"This is page number {n}." for n in range(1, 6)])
    document_id = upload(content=pdf).json()["id"]

    response = client.get(
        f"/documents/{document_id}/chunks",
        params={"offset": 2, "limit": 2},
        headers=auth_headers,
    )
    assert [c["chunk_index"] for c in response.json()] == [2, 3]


# ---------- Deleting ----------
def test_delete_removes_document_chunks_file_and_vectors(
    client, auth_headers, upload, test_settings, db_session, vector_store
):
    document_id = upload().json()["id"]
    assert len(stored_files(test_settings)) == 1

    response = client.delete(f"/documents/{document_id}", headers=auth_headers)
    assert response.status_code == 204

    response = client.get(f"/documents/{document_id}", headers=auth_headers)
    assert response.status_code == 404
    assert document_count(db_session) == 0
    assert chunk_count(db_session) == 0
    assert stored_files(test_settings) == []
    assert vector_store.count(document_id) == 0


def test_delete_missing_document_returns_404(client, auth_headers):
    response = client.delete("/documents/999", headers=auth_headers)
    assert response.status_code == 404


# ---------- Login required ----------
@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("POST", "/documents"),
        ("GET", "/documents"),
        ("GET", "/documents/1"),
        ("GET", "/documents/1/chunks"),
        ("GET", "/documents/search?q=cells"),
        ("DELETE", "/documents/1"),
    ],
)
def test_document_endpoints_require_login(client, make_pdf, method, url):
    files = {"file": ("notes.pdf", make_pdf(), "application/pdf")}
    response = client.request(method, url, files=files if method == "POST" else None)
    assert response.status_code == 401


# ---------- Privacy between users ----------
def test_users_only_list_their_own_documents(
    client, auth_headers, auth_headers_for, upload
):
    upload(filename="sams.pdf")
    ana = auth_headers_for(email="ana@example.com", password="secret456")
    upload(filename="anas.pdf", headers=ana)

    sam_list = client.get("/documents", headers=auth_headers).json()
    ana_list = client.get("/documents", headers=ana).json()

    assert [d["filename"] for d in sam_list] == ["sams.pdf"]
    assert [d["filename"] for d in ana_list] == ["anas.pdf"]


def test_user_cannot_see_or_delete_others_document(
    client, auth_headers, auth_headers_for, upload, test_settings, vector_store
):
    sam_document_id = upload().json()["id"]
    ana = auth_headers_for(email="ana@example.com", password="secret456")

    for method, url in [
        ("GET", f"/documents/{sam_document_id}"),
        ("GET", f"/documents/{sam_document_id}/chunks"),
        ("DELETE", f"/documents/{sam_document_id}"),
    ]:
        assert client.request(method, url, headers=ana).status_code == 404

    # sam's document and file are untouched
    response = client.get(f"/documents/{sam_document_id}", headers=auth_headers)
    assert response.status_code == 200
    assert len(stored_files(test_settings)) == 1
    assert vector_store.count(sam_document_id) == 2
