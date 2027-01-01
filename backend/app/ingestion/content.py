"""The common form that every extractor produces, and how it becomes chunks.

A document's content is split in two kinds:

- Readable text (article, post, transcript) is joined into Document.content,
  and its chunks point back into it with character offsets.
- Derived text (OCR, visual descriptions) exists only in chunks, so it can be
  searched without appearing in the reader. Its chunks have no offsets.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import groupby

from app.ingestion.chunker import TextChunk, chunk_text


READABLE_MODALITIES = frozenset({"article_text", "post_text", "transcript"})
DERIVED_MODALITIES = frozenset({"ocr", "visual_description"})
MODALITIES = READABLE_MODALITIES | DERIVED_MODALITIES


@dataclass
class Segment:
    text: str
    modality: str
    method: str
    start_seconds: float | None = None
    end_seconds: float | None = None
    # Facts about how this text was obtained, such as its language.
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.modality not in MODALITIES:
            raise ValueError(f"Unknown modality: {self.modality}")


@dataclass
class ExtractedContent:
    title: str | None
    segments: list[Segment]
    # Facts about the document as a whole.
    source_metadata: dict = field(default_factory=dict)


@dataclass
class BuiltContent:
    content: str | None  # readable text only
    content_hash: str
    chunks: list[TextChunk]


def _same_provenance(segment: Segment):
    return segment.modality, segment.method, segment.metadata


def build_content(
    segments: list[Segment],
    token_counter: Callable[[str], int],
) -> BuiltContent:
    """
    Chunk segments so that no chunk mixes modality, method or metadata.

    Consecutive segments that share all three are chunked together, so short
    caption lines still form passages of a useful size.
    """

    readable_parts: list[str] = []
    derived_parts: list[str] = []
    readable_length = 0
    chunks: list[TextChunk] = []
    usable = [segment for segment in segments if segment.text.strip()]

    for (modality, method, metadata), group_iterator in groupby(usable, _same_provenance):
        group = list(group_iterator)
        text = "\n".join(segment.text for segment in group)

        # Character range of each segment within this group's text.
        spans = []
        cursor = 0

        for segment in group:
            spans.append((cursor, cursor + len(segment.text), segment))
            cursor += len(segment.text) + 1  # newline separator

        offset = None

        if modality in READABLE_MODALITIES:
            if readable_parts:
                readable_length += 2  # blank line between groups

            offset = readable_length
            readable_parts.append(text)
            readable_length += len(text)
        else:
            derived_parts.append(text)

        for chunk in chunk_text(text, token_counter=token_counter):
            overlapping = [
                segment for start, end, segment in spans
                if start < chunk.end_char and end > chunk.start_char
            ]

            if overlapping:
                chunk.start_seconds = overlapping[0].start_seconds
                chunk.end_seconds = overlapping[-1].end_seconds

            if offset is None:
                chunk.start_char = chunk.end_char = None
            else:
                chunk.start_char += offset
                chunk.end_char += offset

            chunk.chunk_index = len(chunks)
            chunk.modality = modality
            chunk.extraction_method = method
            chunk.source_metadata = dict(metadata)
            chunks.append(chunk)

    content = "\n\n".join(readable_parts)
    everything = "\n\n".join(([content] if content else []) + derived_parts)

    return BuiltContent(
        content=content or None,
        content_hash=hashlib.sha256(everything.encode("utf-8")).hexdigest(),
        chunks=chunks,
    )
