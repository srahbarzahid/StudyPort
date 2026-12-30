def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    """Split text into chunks of at most `chunk_size` characters.

    - Words are never cut in half.
    - Each chunk starts with the last `overlap` characters (whole words)
      of the chunk before it, so an idea split at a border is still
      found in one piece.
    - Extra spaces and line breaks are collapsed into single spaces.
    """
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must be at least 0 and smaller than chunk_size")

    chunks: list[str] = []
    current: list[str] = []  # the words in the chunk being built
    length = 0  # characters in `current`, counting the spaces between words

    for word in text.split():
        added = len(word) + (1 if current else 0)  # +1 for the space before it

        if current and length + added > chunk_size:
            # The chunk is full: save it, then start the next one with an overlap
            chunks.append(" ".join(current))
            current, length = _last_words(current, overlap)
            added = len(word) + (1 if current else 0)

            if length + added > chunk_size:
                # The overlap plus this word is too long: start without overlap
                current, length = [], 0
                added = len(word)

        current.append(word)
        length += added

    if current:
        chunks.append(" ".join(current))

    return chunks


def _last_words(words: list[str], max_chars: int) -> tuple[list[str], int]:
    """Return the last whole words that fit in `max_chars`, and their length."""
    tail: list[str] = []
    length = 0
    for word in reversed(words):
        added = len(word) + (1 if tail else 0)
        if length + added > max_chars:
            break
        tail.insert(0, word)
        length += added
    return tail, length
