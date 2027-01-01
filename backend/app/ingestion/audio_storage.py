
from pathlib import Path


AUDIO_STORAGE_DIR = (
    Path(__file__).resolve().parents[2] / "storage" / "audio"
)


def audio_path(storage_key: str) -> Path:
    """Resolve a generated audio storage key safely."""

    if (
        not storage_key
        or Path(storage_key).name != storage_key
        or "\\" in storage_key
        or storage_key in {".", ".."}
    ):
        raise ValueError("Invalid audio storage key.")

    return AUDIO_STORAGE_DIR / storage_key


def delete_audio_file(storage_key: str | None) -> None:
    if not storage_key:
        return

    try:
        path = audio_path(storage_key)
        path.unlink(missing_ok=True)
    except (ValueError, OSError):
        pass
