"""Embeddings: turning text into a list of numbers that captures its meaning.

Texts that mean similar things get similar numbers, even when they use
different words. The model (all-MiniLM-L6-v2) runs on this computer:
free, private (your PDFs never leave the machine) and no API key needed.
"""

import math
from collections.abc import Callable, Iterable
from functools import lru_cache

from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

Vector = list[float]
EmbedFunction = Callable[[list[str]], Iterable[Iterable[float]]]


class Embedder:
    def __init__(self, embed_function: EmbedFunction) -> None:
        self._embed_function = embed_function

    def embed(self, texts: list[str]) -> list[Vector]:
        """One vector per text, as plain Python floats."""
        if not texts:
            return []
        vectors = self._embed_function(texts)
        return [[float(number) for number in vector] for vector in vectors]


@lru_cache
def get_embedder() -> Embedder:
    """Load the model once (the first call takes a moment), then reuse it."""
    return Embedder(DefaultEmbeddingFunction())


def cosine_similarity(a: Vector, b: Vector) -> float:
    """How alike two vectors point: 1 = same meaning, 0 = unrelated."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    lengths = math.hypot(*a) * math.hypot(*b)
    if lengths == 0:
        raise ValueError("Cannot compare a vector of only zeros")
    return dot / lengths
