
import re
from collections.abc import Callable
from dataclasses import dataclass, field


DEFAULT_CHUNK_SIZE = 220
DEFAULT_CHUNK_OVERLAP = 30


@dataclass
class TextChunk:
    chunk_index: int
    content: str
    token_count: int
    # Offsets into Document.content; both None for derived text.
    start_char: int | None
    end_char: int | None
    start_seconds: float | None = None
    end_seconds: float | None = None
    modality: str = "article_text"
    extraction_method: str | None = None
    source_metadata: dict = field(default_factory=dict)


@dataclass
class TextUnit:
    content: str
    start_char: int
    end_char: int
    token_count: int


def estimate_token_count(text: str) -> int:
    """Approximate token count for lightweight tests and fallback use."""
    return len(re.findall(r"\w+|[^\w\s]", text))


def trim_span(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1

    while end > start and text[end - 1].isspace():
        end -= 1

    return start, end


def split_long_sentence(
    text: str,
    start: int,
    end: int,
    max_tokens: int,
    token_counter: Callable[[str], int],
) -> list[TextUnit]:
    """Split a long sentence at whitespace boundaries, then character boundaries if needed."""
    word_spans = list(re.finditer(r"\S+", text[start:end]))
    units = []

    current_start = None
    current_end = None

    for match in word_spans:
        word_start = start + match.start()
        word_end = start + match.end()

        if current_start is None:
            current_start = word_start
            current_end = word_end
            continue

        candidate = text[current_start:word_end]

        if token_counter(candidate) > max_tokens:
            piece = text[current_start:current_end]
            units.append(
                TextUnit(
                    piece,
                    current_start,
                    current_end,
                    token_counter(piece),
                )
            )

            current_start = word_start

        current_end = word_end

        # A single whitespace-delimited word can exceed the budget.
        word = text[current_start:current_end]

        if token_counter(word) > max_tokens:
            if current_start < word_start:
                piece = text[current_start:word_start]
                units.append(
                    TextUnit(
                        piece,
                        current_start,
                        word_start,
                        token_counter(piece),
                    )
                )

            piece_start = word_start

            for char_end in range(word_start + 1, word_end + 1):
                piece = text[piece_start:char_end]

                if token_counter(piece) > max_tokens:
                    safe_end = char_end - 1
                    piece = text[piece_start:safe_end]

                    if piece:
                        units.append(
                            TextUnit(
                                piece,
                                piece_start,
                                safe_end,
                                token_counter(piece),
                            )
                        )

                    piece_start = safe_end

            if piece_start < word_end:
                piece = text[piece_start:word_end]
                units.append(
                    TextUnit(
                        piece,
                        piece_start,
                        word_end,
                        token_counter(piece),
                    )
                )

            current_start = None
            current_end = None

    if current_start is not None:
        piece = text[current_start:current_end]
        units.append(
            TextUnit(
                piece,
                current_start,
                current_end,
                token_counter(piece),
            )
        )

    return units


def split_into_units(
    text: str,
    max_tokens: int,
    token_counter: Callable[[str], int],
) -> list[TextUnit]:
    units = []

    paragraphs = re.finditer(
        r"\S.*?(?=\n\s*\n|\Z)",
        text,
        flags=re.DOTALL,
    )

    for paragraph in paragraphs:
        paragraph_start = paragraph.start()
        paragraph_text = paragraph.group()

        sentences = re.finditer(
            r"\S.*?(?:[.!?](?=\s|$)|$)",
            paragraph_text,
            flags=re.DOTALL,
        )

        for sentence in sentences:
            start = paragraph_start + sentence.start()
            end = paragraph_start + sentence.end()

            start, end = trim_span(text, start, end)

            if start >= end:
                continue

            sentence_text = text[start:end]
            token_count = token_counter(sentence_text)

            if token_count <= max_tokens:
                units.append(
                    TextUnit(
                        sentence_text,
                        start,
                        end,
                        token_count,
                    )
                )
            else:
                units.extend(
                    split_long_sentence(
                        text,
                        start,
                        end,
                        max_tokens,
                        token_counter,
                    )
                )

    return units


def make_chunk(
    text: str,
    units: list[TextUnit],
    chunk_index: int,
    token_counter: Callable[[str], int],
) -> TextChunk:
    start = units[0].start_char
    end = units[-1].end_char

    content = text[start:end]

    return TextChunk(
        chunk_index=chunk_index,
        content=content,
        token_count=token_counter(content),
        start_char=start,
        end_char=end,
    )


def chunk_text(
    text: str,
    max_tokens: int = DEFAULT_CHUNK_SIZE,
    overlap_tokens: int = DEFAULT_CHUNK_OVERLAP,
    token_counter: Callable[[str], int] = estimate_token_count,
) -> list[TextChunk]:
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")

    if overlap_tokens < 0:
        raise ValueError("overlap_tokens cannot be negative")

    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be smaller than max_tokens")

    if not text or not text.strip():
        return []

    units = split_into_units(text, max_tokens, token_counter)

    if not units:
        return []

    chunks = []
    current_units = []
    has_new_units = False

    for unit in units:
        if current_units:
            candidate = text[
                current_units[0].start_char:unit.end_char
            ]

            if token_counter(candidate) > max_tokens:
                if has_new_units:
                    chunks.append(
                        make_chunk(
                            text,
                            current_units,
                            len(chunks),
                            token_counter,
                        )
                    )

                    # Retain as many complete trailing units as fit
                    # within the requested overlap budget.
                    overlap_units = []

                    for previous in reversed(current_units):
                        proposed = [
                            previous,
                            *overlap_units,
                        ]

                        overlap_text = text[
                            proposed[0].start_char:
                            proposed[-1].end_char
                        ]

                        if token_counter(overlap_text) > overlap_tokens:
                            break

                        overlap_units = proposed

                    current_units = overlap_units
                    has_new_units = False

                if current_units:
                    candidate = text[
                        current_units[0].start_char:unit.end_char
                    ]

                    if token_counter(candidate) > max_tokens:
                        current_units = []

        current_units.append(unit)
        has_new_units = True

    if current_units and has_new_units:
        chunks.append(
            make_chunk(
                text,
                current_units,
                len(chunks),
                token_counter,
            )
        )

    return chunks
