from itertools import pairwise

import pytest

from app.services.chunking import chunk_text

WORDS = " ".join(f"word{i}" for i in range(300))  # a long text of unique words


def test_empty_text_gives_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_short_text_is_one_clean_chunk():
    assert chunk_text("Hello   world\n\nagain") == ["Hello world again"]


def test_long_text_is_split_into_chunks_within_size():
    chunks = chunk_text(WORDS, chunk_size=100, overlap=20)
    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_words_are_never_cut():
    original_words = set(WORDS.split())
    for chunk in chunk_text(WORDS, chunk_size=50, overlap=15):
        for word in chunk.split():
            assert word in original_words


def test_no_text_is_lost():
    chunks = chunk_text(WORDS, chunk_size=80, overlap=0)
    assert " ".join(chunks) == WORDS


def test_chunks_overlap():
    chunks = chunk_text(WORDS, chunk_size=100, overlap=30)
    for previous, current in pairwise(chunks):
        last_word = previous.split()[-1]
        assert current.split()[0] in previous.split()  # starts with old words
        assert last_word in current.split()  # carries the border word over


def test_word_longer_than_chunk_size_gets_its_own_chunk():
    long_word = "x" * 30
    assert chunk_text(f"a {long_word} b", chunk_size=10, overlap=2) == [
        "a",
        long_word,
        "b",
    ]


@pytest.mark.parametrize(
    ("chunk_size", "overlap"),
    [(0, 0), (100, -1), (100, 100), (100, 150)],
    ids=["size-zero", "negative-overlap", "overlap-equals-size", "overlap-too-big"],
)
def test_invalid_settings_rejected(chunk_size, overlap):
    with pytest.raises(ValueError):
        chunk_text("some text", chunk_size=chunk_size, overlap=overlap)
