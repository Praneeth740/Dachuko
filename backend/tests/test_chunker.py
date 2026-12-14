import pytest

from app.ingestion.chunker import (
    chunk_text,
    estimate_token_count,
)


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


def test_short_text_returns_one_chunk():
    text = "Linux uses copy-on-write during fork operations."

    chunks = chunk_text(text)

    assert len(chunks) == 1
    assert chunks[0].content == text
    assert chunks[0].chunk_index == 0


def test_chunk_indexes_are_sequential():
    text = (
        "Alpha beta gamma delta epsilon. "
        "Zeta eta theta iota kappa. "
        "Lambda mu nu xi omicron."
    )

    chunks = chunk_text(
        text,
        max_tokens=8,
        overlap_tokens=2,
    )

    assert [chunk.chunk_index for chunk in chunks] == list(
        range(len(chunks))
    )


def test_chunks_respect_token_limit():
    text = (
        "Alpha beta gamma delta epsilon. "
        "Zeta eta theta iota kappa. "
        "Lambda mu nu xi omicron. "
        "Pi rho sigma tau upsilon."
    )

    chunks = chunk_text(
        text,
        max_tokens=12,
        overlap_tokens=6,
    )

    assert len(chunks) > 1

    for chunk in chunks:
        assert chunk.token_count <= 12
        assert chunk.token_count == estimate_token_count(chunk.content)


def test_adjacent_chunks_have_overlap():
    text = (
        "Alpha beta gamma delta epsilon. "
        "Zeta eta theta iota kappa. "
        "Lambda mu nu xi omicron. "
        "Pi rho sigma tau upsilon."
    )

    chunks = chunk_text(
        text,
        max_tokens=12,
        overlap_tokens=6,
    )

    assert len(chunks) >= 2

    # The final sentence of the first chunk should also
    # appear at the beginning of the second chunk.
    first_sentences = chunks[0].content.split(". ")
    last_sentence = first_sentences[-1]

    assert last_sentence in chunks[1].content


def test_character_offsets_point_to_original_text():
    text = (
        "First paragraph explains virtual memory.\n\n"
        "Second paragraph explains page tables.\n\n"
        "Third paragraph explains copy-on-write."
    )

    chunks = chunk_text(
        text,
        max_tokens=8,
        overlap_tokens=2,
    )

    for chunk in chunks:
        assert text[chunk.start_char:chunk.end_char] == chunk.content


def test_long_sentence_is_split():
    text = (
        "one two three four five six seven eight nine ten eleven twelve."
    )

    chunks = chunk_text(
        text,
        max_tokens=4,
        overlap_tokens=1,
    )

    assert len(chunks) > 1

    for chunk in chunks:
        assert chunk.token_count <= 4


def test_invalid_chunk_size_raises_error():
    with pytest.raises(ValueError):
        chunk_text("Some text.", max_tokens=0)


def test_invalid_overlap_raises_error():
    with pytest.raises(ValueError):
        chunk_text(
            "Some text.",
            max_tokens=10,
            overlap_tokens=10,
        )
