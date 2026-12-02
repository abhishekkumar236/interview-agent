import re

# Tried in order: paragraphs, lines, sentences, words.
_SEPARATORS = [r"\n\s*\n", r"\n", r"(?<=[.!?])\s+", r"\s+"]


class TextChunker:
    """
    Splits text into chunks of at most `max_chars`, breaking at the largest natural boundary
    that fits. Each chunk starts with the end of the previous one (`overlap_chars`), so a
    sentence cut at a boundary still has its context in one chunk.

    max 1000 chars: a resume section ("Experience at Acme ...") usually fits in one chunk,
    which keeps a search hit meaningful on its own.
    """

    def __init__(self, max_chars: int = 1000, overlap_chars: int = 150) -> None:
        self._max_chars = max_chars
        self._overlap_chars = overlap_chars

    def split(self, text: str) -> list[str]:
        pieces = self._pieces(text.strip(), level=0)
        chunks: list[str] = []
        current: list[str] = []
        size = 0
        for piece in pieces:
            if current and size + len(piece) + 1 > self._max_chars:
                chunks.append("\n".join(current))
                current = self._overlap(current, next_piece=piece)
                size = sum(len(p) + 1 for p in current)
            current.append(piece)
            size += len(piece) + 1
        if current:
            chunks.append("\n".join(current))
        return chunks

    def _pieces(self, text: str, level: int) -> list[str]:
        """Breaks text into pieces no longer than max_chars, using the largest boundary possible."""
        if len(text) <= self._max_chars:
            return [text] if text else []
        if level == len(_SEPARATORS):  # one "word" longer than a chunk: cut it
            return [
                text[i : i + self._max_chars]
                for i in range(0, len(text), self._max_chars)
            ]
        pieces: list[str] = []
        for part in re.split(_SEPARATORS[level], text):
            pieces.extend(self._pieces(part.strip(), level + 1))
        return pieces

    def _overlap(self, previous: list[str], next_piece: str) -> list[str]:
        """The last pieces of the previous chunk that fit in overlap_chars (and leave room)."""
        tail: list[str] = []
        size = 0
        for piece in reversed(previous):
            if size + len(piece) + 1 > self._overlap_chars:
                break
            tail.insert(0, piece)
            size += len(piece) + 1
        if size + len(next_piece) + 1 > self._max_chars:
            return []
        return tail
