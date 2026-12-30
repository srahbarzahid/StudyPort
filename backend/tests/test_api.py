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
