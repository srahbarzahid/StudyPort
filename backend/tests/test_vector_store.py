from app.models import DocumentChunkDB
from app.services.vector_store import chunk_id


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
