"""Audio playback for JARIS voice output."""

from __future__ import annotations

import asyncio
import logging
import threading

import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)


class AudioPlayer:
    """Plays audio through the speaker with support for interruption."""

    def __init__(self, sample_rate: int = 24000) -> None:
        self.sample_rate = sample_rate
        self._playing = False
        self._interrupt = threading.Event()

    async def play(self, audio: np.ndarray, sample_rate: int | None = None) -> None:
        """Play audio through the speaker. Can be interrupted via stop().

        Args:
            audio: Audio as float32 numpy array.
            sample_rate: Override sample rate for this playback.
        """
        self._playing = True
        self._interrupt.clear()
        sr = sample_rate or self.sample_rate

        try:
            await asyncio.to_thread(self._play_sync, audio, sr)
        finally:
            self._playing = False

    def _play_sync(self, audio: np.ndarray, sample_rate: int) -> None:
        """Synchronous playback — runs in thread pool."""
        try:
            # Play in chunks so we can check for interruption
            chunk_size = sample_rate  # 1 second chunks
            for i in range(0, len(audio), chunk_size):
                if self._interrupt.is_set():
                    logger.info("Playback interrupted")
                    return
                chunk = audio[i : i + chunk_size]
                sd.play(chunk, sample_rate)
                sd.wait()
        except Exception as e:
            logger.error(f"Playback error: {e}")

    def stop(self) -> None:
        """Stop current playback (for barge-in)."""
        self._interrupt.set()
        sd.stop()
        self._playing = False

    @property
    def is_playing(self) -> bool:
        return self._playing
