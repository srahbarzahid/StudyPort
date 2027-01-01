import pytest

from app.services.embeddings import Embedder, cosine_similarity, get_embedder


# ---------- Embedder (with a fake model) ----------
class FakeEmbedFunction:
    def __init__(self):
        self.calls = []

    def __call__(self, texts):
        self.calls.append(texts)
        return [[float(len(text)), 1] for text in texts]  # int 1 on purpose


def test_embed_returns_one_vector_of_floats_per_text():
    vectors = Embedder(FakeEmbedFunction()).embed(["hi", "hello"])
    assert vectors == [[2.0, 1.0], [5.0, 1.0]]
    assert all(isinstance(number, float) for vector in vectors for number in vector)


def test_embed_nothing_does_not_call_the_model():
    fake = FakeEmbedFunction()
    assert Embedder(fake).embed([]) == []
    assert fake.calls == []


# ---------- Cosine similarity ----------
@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ([1.0, 2.0], [1.0, 2.0], 1.0),
        ([1.0, 2.0], [2.0, 4.0], 1.0),
        ([1.0, 0.0], [0.0, 1.0], 0.0),
        ([1.0, 0.0], [-1.0, 0.0], -1.0),
    ],
    ids=["same", "same-direction-longer", "unrelated", "opposite"],
)
def test_cosine_similarity(a, b, expected):
    assert cosine_similarity(a, b) == pytest.approx(expected)


def test_cosine_similarity_rejects_zero_vector():
    with pytest.raises(ValueError, match="only zeros"):
        cosine_similarity([0.0, 0.0], [1.0, 2.0])


def test_cosine_similarity_rejects_different_lengths():
    with pytest.raises(ValueError):
        cosine_similarity([1.0, 2.0], [1.0, 2.0, 3.0])


# ---------- The real model (runs on this computer, no internet after setup) ----------
def test_real_model_understands_meaning():
    plants, photosynthesis, stocks = get_embedder().embed(
        [
            "Plants make food from sunlight.",
            "Photosynthesis turns light into sugar.",
            "The stock market fell today.",
        ]
    )
    assert len(plants) == 384
    # Different words, same topic: much closer than an unrelated sentence
    assert cosine_similarity(plants, photosynthesis) > 0.4
    assert cosine_similarity(plants, stocks) < 0.2
