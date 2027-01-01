
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


WHISPER_MODEL_NAME = "tiny"


@dataclass
class AudioSegment:
    text: str
    start: float
    end: float


@dataclass
class AudioTranscript:
    segments: list[AudioSegment]
    language: str
    model: str


@lru_cache(maxsize=1)
def get_whisper_model():
    from faster_whisper import WhisperModel

    return WhisperModel(
        WHISPER_MODEL_NAME,
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        num_workers=1,
    )


def transcribe_audio(audio_file: str | Path) -> AudioTranscript:
    path = Path(audio_file)

    if not path.is_file():
        raise FileNotFoundError("Audio file does not exist.")

    model = get_whisper_model()

    whisper_segments, info = model.transcribe(
        str(path),
        beam_size=5,
        vad_filter=True,
    )

    segments = []

    # Consume the generator here, while running in the worker thread.
    for item in whisper_segments:
        text = item.text.strip()

        if not text:
            continue

        segments.append(
            AudioSegment(
                text=text,
                start=float(item.start),
                end=float(item.end),
            )
        )

    if not segments:
        raise ValueError("No speech could be detected in this audio.")

    return AudioTranscript(
        segments=segments,
        language=info.language or "unknown",
        model=WHISPER_MODEL_NAME,
    )
