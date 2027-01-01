
from types import SimpleNamespace

import pytest

from app.ingestion import audio_transcriber


class FakeWhisperModel:
    def transcribe(self, path, **kwargs):
        segments = [
            SimpleNamespace(
                text=" Hello Dachuko.",
                start=0.0,
                end=2.5,
            ),
            SimpleNamespace(
                text=" Semantic search is useful.",
                start=2.5,
                end=5.0,
            ),
        ]

        return iter(segments), SimpleNamespace(language="en")


def test_transcribe_audio_returns_timestamped_segments(
    tmp_path,
    monkeypatch,
):
    audio_file = tmp_path / "sample.wav"
    audio_file.write_bytes(b"fake audio")

    monkeypatch.setattr(
        audio_transcriber,
        "get_whisper_model",
        lambda: FakeWhisperModel(),
    )

    result = audio_transcriber.transcribe_audio(audio_file)

    assert result.language == "en"
    assert result.model == "tiny"
    assert len(result.segments) == 2

    assert result.segments[0].text == "Hello Dachuko."
    assert result.segments[0].start == 0.0
    assert result.segments[0].end == 2.5

    assert result.segments[1].text == "Semantic search is useful."
    assert result.segments[1].start == 2.5


def test_transcribe_audio_rejects_missing_file():
    with pytest.raises(FileNotFoundError):
        audio_transcriber.transcribe_audio(
            "/nonexistent/audio.wav"
        )


def test_transcribe_audio_rejects_empty_transcript(
    tmp_path,
    monkeypatch,
):
    audio_file = tmp_path / "silent.wav"
    audio_file.write_bytes(b"fake audio")

    class EmptyModel:
        def transcribe(self, path, **kwargs):
            return iter([]), SimpleNamespace(language="en")

    monkeypatch.setattr(
        audio_transcriber,
        "get_whisper_model",
        lambda: EmptyModel(),
    )

    with pytest.raises(ValueError, match="No speech"):
        audio_transcriber.transcribe_audio(audio_file)
