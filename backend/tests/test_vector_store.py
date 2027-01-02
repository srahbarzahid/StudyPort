import uuid

import chromadb
import pytest

from app.models import DocumentChunkDB
from app.services.embeddings import get_embedder
from app.services.vector_store import VectorStore, chunk_id, open_collection, read_int


def make_chunks(*texts: str) -> list[DocumentChunkDB]:
    return [
        DocumentChunkDB(chunk_index=index, page_number=index + 1, content=text)
        for index, text in enumerate(texts)
    ]


def test_chunk_id():
    assert chunk_id(document_id=12, chunk_index=0) == "12:0"


def test_add_chunks_stores_text_vectors_and_labels(vector_store):
    vector_store.add_chunks(
        user_id=7, document_id=3, chunks=make_chunks("Cells", "DNA")
    )

    stored = vector_store.collection.get(
        ids=["3:0", "3:1"], include=["documents", "metadatas", "embeddings"]
    )
    assert stored["ids"] == ["3:0", "3:1"]
    assert stored["documents"] == ["Cells", "DNA"]
    assert stored["metadatas"][1] == {
        "user_id": 7,
        "document_id": 3,
        "page_number": 2,
        "chunk_index": 1,
    }
    assert len(stored["embeddings"][0]) == 3  # the fake model makes 3 numbers


def test_adding_the_same_chunks_again_does_not_duplicate(vector_store):
    chunks = make_chunks("Cells", "DNA")
    vector_store.add_chunks(user_id=7, document_id=3, chunks=chunks)
    vector_store.add_chunks(user_id=7, document_id=3, chunks=chunks)
    assert vector_store.count(3) == 2


def test_no_chunks_stores_nothing(vector_store):
    vector_store.add_chunks(user_id=7, document_id=3, chunks=[])
    assert vector_store.collection.count() == 0


def test_delete_document_removes_only_that_document(vector_store):
    vector_store.add_chunks(user_id=7, document_id=3, chunks=make_chunks("A", "B"))
    vector_store.add_chunks(user_id=7, document_id=4, chunks=make_chunks("C"))

    vector_store.delete_document(3)
    assert vector_store.count(3) == 0
    assert vector_store.count(4) == 1


def test_deleting_a_missing_document_is_fine(vector_store):
    vector_store.delete_document(999)  # no error
    assert vector_store.count(999) == 0


def test_read_int():
    assert read_int({"page_number": 3}, "page_number") == 3
    with pytest.raises(TypeError, match="whole number"):
        read_int({"page_number": "3"}, "page_number")


# ---------- Search ----------
def test_search_returns_the_best_match_first(vector_store):
    vector_store.add_chunks(
        user_id=7, document_id=3, chunks=make_chunks("Cells", "DNA")
    )

    hits = vector_store.search(user_id=7, question="DNA")
    assert hits[0].content == "DNA"
    assert hits[0].page_number == 2
    assert hits[0].document_id == 3
    assert hits[0].score == pytest.approx(1.0)


def test_search_never_returns_another_users_chunks(vector_store):
    vector_store.add_chunks(user_id=7, document_id=3, chunks=make_chunks("Cells"))
    vector_store.add_chunks(user_id=8, document_id=4, chunks=make_chunks("Cells"))

    hits = vector_store.search(user_id=8, question="Cells")
    assert [hit.document_id for hit in hits] == [4]


def test_search_can_look_in_one_document(vector_store):
    vector_store.add_chunks(user_id=7, document_id=3, chunks=make_chunks("A", "B"))
    vector_store.add_chunks(user_id=7, document_id=4, chunks=make_chunks("A", "B"))

    hits = vector_store.search(user_id=7, question="A", document_id=4)
    assert {hit.document_id for hit in hits} == {4}


def test_search_limit(vector_store):
    vector_store.add_chunks(user_id=7, document_id=3, chunks=make_chunks("A", "B", "C"))
    assert len(vector_store.search(user_id=7, question="A", limit=2)) == 2


def test_search_with_nothing_stored_finds_nothing(vector_store):
    assert vector_store.search(user_id=7, question="Cells") == []


# ---------- The real model: search by meaning, not by words ----------
@pytest.fixture
def real_vector_store():
    client = chromadb.EphemeralClient()
    name = f"test-{uuid.uuid4().hex}"
    yield VectorStore(open_collection(client, name), get_embedder())
    client.delete_collection(name)


def test_real_search_finds_the_right_page_by_meaning(real_vector_store):
    real_vector_store.add_chunks(
        user_id=1,
        document_id=1,
        chunks=make_chunks(
            "The French Revolution began in 1789.",
            "Photosynthesis turns sunlight, water and carbon dioxide into sugar.",
            "The stock market fell sharply today.",
        ),
    )

    # Not one word in common with page 2, but the same meaning
    best = real_vector_store.search(user_id=1, question="How do plants get energy?")[0]
    assert best.page_number == 2
