import itertools

from ai_agent.modules.documents.chunking import TextChunker


def test_short_text_is_one_chunk_kept_as_written() -> None:
    assert TextChunker(max_chars=100).split("Asha Rao\n\nSales lead") == [
        "Asha Rao\n\nSales lead"
    ]


def test_empty_text_has_no_chunks() -> None:
    assert TextChunker().split("   ") == []


def test_chunks_never_exceed_the_limit_and_keep_every_word() -> None:
    # 12 paragraphs of ~200 characters each.
    paragraphs = [" ".join(f"p{p}w{w}." for w in range(40)) for p in range(12)]
    text = "\n\n".join(paragraphs)

    chunks = TextChunker(max_chars=300, overlap_chars=60).split(text)

    assert len(chunks) > 1
    assert all(len(chunk) <= 300 for chunk in chunks)
    words_in_chunks = set(" ".join(chunks).split())
    assert set(text.split()) <= words_in_chunks


def test_breaks_between_paragraphs_when_they_fit() -> None:
    first = "Experience: " + "sold software " * 20
    second = "Education: " + "studied commerce " * 20

    chunks = TextChunker(max_chars=400, overlap_chars=0).split(f"{first}\n\n{second}")

    assert chunks == [first.strip(), second.strip()]


def test_next_chunk_starts_with_the_end_of_the_previous_one() -> None:
    sentences = [f"Sentence number {i} is here." for i in range(30)]

    chunks = TextChunker(max_chars=200, overlap_chars=60).split(" ".join(sentences))

    assert len(chunks) > 1
    for previous, current in itertools.pairwise(chunks):
        previous_lines = previous.split("\n")
        current_lines = current.split("\n")
        # Starts inside the previous chunk, and repeats its last sentence.
        assert current_lines[0] in previous_lines
        assert previous_lines[-1] in current_lines


def test_a_word_longer_than_a_chunk_is_cut() -> None:
    chunks = TextChunker(max_chars=50, overlap_chars=0).split("x" * 120)

    assert chunks == ["x" * 50, "x" * 50, "x" * 20]
