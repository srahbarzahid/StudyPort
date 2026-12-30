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
def test_upload_valid_pdf(client):
    files = {"file": ("notes.pdf", b"%PDF-1.4 fake test content", "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 200
    assert response.json()["status"] == "validated"


def test_upload_non_pdf_rejected(client):
    files = {"file": ("notes.txt", b"hello", "text/plain")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400


def test_upload_fake_pdf_rejected(client):
    files = {"file": ("fake.pdf", b"\x89PNG not a pdf", "application/pdf")}
    response = client.post("/documents", files=files)
    assert response.status_code == 400
