"""The vector store: the embedding of every PDF chunk, kept in ChromaDB
so chunks can be found by meaning.

PostgreSQL stays the source of truth. ChromaDB is a search index built
from it, so the two must always agree: add together, delete together.
"""

from collections.abc import Sequence

import chromadb
from chromadb.api.models.Collection import Collection

from app.models import DocumentChunkDB
from app.services.embeddings import Embedder

COLLECTION_NAME = "document_chunks"


def open_collection(
    client: chromadb.ClientAPI, name: str = COLLECTION_NAME
) -> Collection:
    """Open (or create) the collection that holds the chunk vectors."""
    return client.get_or_create_collection(
        name=name,
        embedding_function=None,  # we always pass our own embeddings
        configuration={"hnsw": {"space": "cosine"}},  # compare by meaning
    )


def chunk_id(document_id: int, chunk_index: int) -> str:
    """A unique id per chunk, e.g. "12:0" = document 12, first chunk."""
    return f"{document_id}:{chunk_index}"


class VectorStore:
    def __init__(self, collection: Collection, embedder: Embedder) -> None:
        self.collection = collection
        self._embedder = embedder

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
            embeddings=self._embedder.embed(texts),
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
