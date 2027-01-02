"""The vector store: the embedding of every PDF chunk, kept in ChromaDB
so chunks can be found by meaning.

PostgreSQL stays the source of truth. ChromaDB is a search index built
from it, so the two must always agree: add together, delete together.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.api.types import PyEmbedding, Where

from app.models import DocumentChunkDB
from app.services.embeddings import Embedder

COLLECTION_NAME = "document_chunks"


def open_collection(client: ClientAPI, name: str = COLLECTION_NAME) -> Collection:
    """Open (or create) the collection that holds the chunk vectors."""
    return client.get_or_create_collection(
        name=name,
        embedding_function=None,  # we always pass our own embeddings
        configuration={"hnsw": {"space": "cosine"}},  # compare by meaning
    )


def chunk_id(document_id: int, chunk_index: int) -> str:
    """A unique id per chunk, e.g. "12:0" = document 12, first chunk."""
    return f"{document_id}:{chunk_index}"


def read_int(label: Mapping[str, object], key: str) -> int:
    """Read a whole number we stored in a chunk's label."""
    value = label[key]
    if not isinstance(value, int):
        raise TypeError(f"Label {key!r} should be a whole number, not {value!r}")
    return value


@dataclass(frozen=True)
class SearchHit:
    """One chunk found by a search."""

    document_id: int
    chunk_index: int
    page_number: int
    content: str
    score: float  # 1 = same meaning, 0 = unrelated


class VectorStore:
    def __init__(self, collection: Collection, embedder: Embedder) -> None:
        self.collection = collection
        self._embedder = embedder

    def _embed(self, texts: list[str]) -> list[PyEmbedding]:
        """Our vectors, as the list type ChromaDB's code asks for."""
        return list(self._embedder.embed(texts))

    def add_chunks(
        self, user_id: int, document_id: int, chunks: Sequence[DocumentChunkDB]
    ) -> None:
        """Embed the chunks and store them, labelled with who and where."""
        if not chunks:
            return
        texts = [chunk.content for chunk in chunks]
        self.collection.upsert(
            ids=[chunk_id(document_id, chunk.chunk_index) for chunk in chunks],
            documents=texts,
            embeddings=self._embed(texts),
            metadatas=[
                {
                    "user_id": user_id,
                    "document_id": document_id,
                    "page_number": chunk.page_number,
                    "chunk_index": chunk.chunk_index,
                }
                for chunk in chunks
            ],
        )

    def delete_document(self, document_id: int) -> None:
        """Remove every vector of one document."""
        self.collection.delete(where={"document_id": document_id})

    def count(self, document_id: int) -> int:
        """How many vectors one document has."""
        found = self.collection.get(where={"document_id": document_id}, include=[])
        return len(found["ids"])

    def search(
        self,
        user_id: int,
        question: str,
        document_id: int | None = None,
        limit: int = 5,
    ) -> list[SearchHit]:
        """The chunks closest in meaning to the question, best first.
        Only ever looks in this user's own documents."""
        where: Where = {"user_id": user_id}
        if document_id is not None:
            where = {"$and": [{"user_id": user_id}, {"document_id": document_id}]}

        result = self.collection.query(
            query_embeddings=self._embed([question]),
            n_results=limit,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        # Chroma answers a list per question. We asked one, so take [0].
        texts = (result["documents"] or [[]])[0]
        labels = (result["metadatas"] or [[]])[0]
        distances = (result["distances"] or [[]])[0]
        return [
            SearchHit(
                document_id=read_int(label, "document_id"),
                chunk_index=read_int(label, "chunk_index"),
                page_number=read_int(label, "page_number"),
                content=text,
                score=round(1 - distance, 3),  # cosine distance -> similarity
            )
            for text, label, distance in zip(texts, labels, distances, strict=True)
        ]
