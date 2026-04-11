"""Voice clone reference management for JARIS."""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def ensure_voice_directory(data_dir: Path) -> Path:
    """Ensure the voices directory exists and return its path."""
    voices_dir = data_dir / "voices"
    voices_dir.mkdir(parents=True, exist_ok=True)
    return voices_dir


def get_voice_reference(data_dir: Path, reference_name: str = "jarvis_reference.wav") -> Path | None:
    """Get the path to the voice reference file, if it exists."""
    ref_path = data_dir / "voices" / reference_name
    if ref_path.exists():
        return ref_path
    return None


def list_voice_references(data_dir: Path) -> list[Path]:
    """List all available voice reference files."""
    voices_dir = data_dir / "voices"
    if not voices_dir.exists():
        return []
    return sorted(voices_dir.glob("*.wav"))
