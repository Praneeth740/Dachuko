
from functools import lru_cache

from sentence_transformers import SentenceTransformer


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384
MAX_SEQUENCE_LENGTH = 256
DEFAULT_BATCH_SIZE = 16


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu",
    )

    model.max_seq_length = MAX_SEQUENCE_LENGTH

    return model


def generate_embeddings(
    texts: list[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[list[float]]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")

    if not texts:
        return []

    if any(not text.strip() for text in texts):
        raise ValueError("Texts cannot contain empty strings")

    model = get_embedding_model()

    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    if embeddings.shape != (len(texts), EMBEDDING_DIMENSION):
        raise RuntimeError("Unexpected embedding dimensions")

    return embeddings.tolist()
