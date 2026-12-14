
import numpy as np
import pytest

from app.ingestion.embedder import (
    EMBEDDING_DIMENSION,
    generate_embeddings,
)


def test_empty_input_returns_empty_list():
    assert generate_embeddings([]) == []


def test_generate_embeddings_returns_correct_dimensions():
    texts = [
        "Linux uses copy-on-write.",
        "The operating system manages virtual memory.",
    ]

    embeddings = generate_embeddings(texts)

    assert len(embeddings) == 2

    for embedding in embeddings:
        assert len(embedding) == EMBEDDING_DIMENSION


def test_embeddings_are_finite():
    embeddings = generate_embeddings([
        "Linux uses copy-on-write."
    ])

    assert np.isfinite(embeddings).all()


def test_embeddings_are_normalized():
    embeddings = generate_embeddings([
        "Linux uses copy-on-write.",
        "The Earth revolves around the Sun.",
    ])

    for embedding in embeddings:
        norm = np.linalg.norm(embedding)
        assert norm == pytest.approx(1.0, abs=1e-5)


def test_empty_string_is_rejected():
    with pytest.raises(ValueError):
        generate_embeddings([""])
