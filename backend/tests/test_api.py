# ---------- Health ----------
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ---------- Chat ----------
def test_chat_echo(client):
    response = client.post("/chat", json={"question": "What is RAG?"})
    assert response.status_code == 200
    assert "What is RAG?" in response.json()["answer"]


def test_chat_empty_question_rejected(client):
    response = client.post("/chat", json={"question": ""})
    assert response.status_code == 422


# ---------- Documents ----------
def test_upload_valid_pdf(client, make_pdf):
    pdf = make_pdf(["Photosynthesis turns light into sugar."])
    files = {"file": ("notes.pdf", pdf, "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "processed"
    assert data["page_count"] == 1
    assert data["chunk_count"] == 1


def test_upload_non_pdf_rejected(client):
    files = {"file": ("notes.txt", b"hello", "text/plain")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400


def test_upload_fake_pdf_rejected(client):
    files = {"file": ("fake.pdf", b"\x89PNG not a pdf", "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400


def test_upload_broken_pdf_rejected(client):
    files = {"file": ("broken.pdf", b"%PDF-1.4 not really a pdf", "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400


def test_upload_pdf_without_text_rejected(client, make_pdf):
    files = {"file": ("scan.pdf", make_pdf([""]), "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400
    assert "No text found" in response.json()["detail"]
