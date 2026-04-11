"""Speech-to-text transcription using faster-whisper."""

from __future__ import annotations

import asyncio
import logging

import numpy as np
from faster_whisper import WhisperModel

from jaris.config import STTConfig

logger = logging.getLogger(__name__)


class Transcriber:
    """Transcribes audio to text using faster-whisper."""

    def __init__(self, config: STTConfig) -> None:
        self.config = config
        self._model: WhisperModel | None = None

    def load(self) -> None:
        """Load the Whisper model. This downloads on first run."""
        logger.info(f"Loading Whisper model: {self.config.model} (this may take a moment)...")
        self._model = WhisperModel(
            self.config.model,
            device=self.config.device,
            compute_type=self.config.compute_type,
        )
        logger.info(f"Whisper model loaded: {self.config.model}")

    def _transcribe_sync(self, audio: np.ndarray) -> str:
        """Synchronous transcription — runs in thread pool."""
        if self._model is None:
            raise RuntimeError("Whisper model not loaded. Call load() first.")

        segments, info = self._model.transcribe(
            audio,
            language=self.config.language,
            beam_size=5,
            vad_filter=True,
        )

        text = " ".join(segment.text.strip() for segment in segments)
        logger.info(f"Transcribed ({info.language}, {info.duration:.1f}s): {text}")
        return text

    async def transcribe(self, audio: np.ndarray) -> str:
        """Transcribe audio to text. Runs in a thread pool to avoid blocking.

        Args:
            audio: Audio as float32 numpy array, 16kHz mono.

        Returns:
            Transcribed text string.
        """
        return await asyncio.to_thread(self._transcribe_sync, audio)
