"""Audio playback — simple and reliable."""

from __future__ import annotations

import asyncio
import logging
import threading

import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)

FADE_SAMPLES = 480  # 20ms at 24kHz


class AudioPlayer:
    """Plays audio. Simple sd.play() with fade-in/out for click-free output."""

    def __init__(self, sample_rate: int = 24000) -> None:
        self.sample_rate = sample_rate
        self._playing = False
        self._interrupt = threading.Event()

    async def play(self, audio: np.ndarray, sample_rate: int | None = None) -> None:
        """Play audio click-free. Blocks until done or interrupted."""
        sr = sample_rate or self.sample_rate
        self._playing = True
        self._interrupt.clear()

        # Fade-in/out to prevent any clicks
        n = min(FADE_SAMPLES, len(audio) // 4)
        if n > 1:
            audio = audio.copy()
            audio[:n] *= np.linspace(0, 1, n, dtype=np.float32)
            audio[-n:] *= np.linspace(1, 0, n, dtype=np.float32)

        await asyncio.to_thread(self._play_sync, audio, sr)
        self._playing = False

    def _play_sync(self, audio: np.ndarray, sr: int) -> None:
        try:
            sd.play(audio, sr)
            # Wait in small intervals so we can check for interrupts
            while sd.get_stream().active:
                if self._interrupt.is_set():
                    sd.stop()
                    return
                self._interrupt.wait(timeout=0.05)
        except Exception as e:
            logger.error(f"Playback error: {e}")

    def stop(self) -> None:
        """Stop playback immediately (for barge-in)."""
        self._interrupt.set()
        sd.stop()
        self._playing = False

    @property
    def is_playing(self) -> bool:
        return self._playing

    def close(self) -> None:
        sd.stop()
