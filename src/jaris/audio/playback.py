"""Audio playback — click-free persistent output stream."""

from __future__ import annotations

import asyncio
import logging
import queue
import threading

import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)

# Fade duration in samples (10ms at 24kHz = 240 samples)
FADE_SAMPLES = 240
# Silence padding after audio (100ms at 24kHz)
SILENCE_PAD_SAMPLES = 2400


def apply_fade(audio: np.ndarray) -> np.ndarray:
    """Apply fade-in at start and fade-out at end to prevent clicks."""
    n = min(FADE_SAMPLES, len(audio) // 4)
    if n < 2:
        return audio
    result = audio.copy()
    result[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
    result[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
    return result


class AudioPlayer:
    """Plays audio through a persistent output stream — no clicks."""

    def __init__(self, sample_rate: int = 24000) -> None:
        self.sample_rate = sample_rate
        self._playing = False
        self._interrupt = threading.Event()
        self._audio_queue: queue.Queue[np.ndarray | None] = queue.Queue()
        self._stream: sd.OutputStream | None = None
        self._done_event = threading.Event()

    def _callback(self, outdata: np.ndarray, frames: int, time_info, status) -> None:
        if status:
            logger.warning(f"Playback status: {status}")

        filled = 0
        while filled < frames:
            try:
                chunk = self._audio_queue.get_nowait()
            except queue.Empty:
                # No data — fill with silence, keep stream running
                outdata[filled:, 0] = 0.0
                return

            if chunk is None:
                # Sentinel — fill rest with silence, signal done, keep stream alive
                outdata[filled:, 0] = 0.0
                self._done_event.set()
                return

            needed = frames - filled
            if len(chunk) <= needed:
                outdata[filled : filled + len(chunk), 0] = chunk
                filled += len(chunk)
            else:
                outdata[filled:, 0] = chunk[:needed]
                self._audio_queue.put(chunk[needed:])
                filled = frames

    def _ensure_stream(self, sample_rate: int) -> None:
        if self._stream is not None and self._stream.active and self.sample_rate == sample_rate:
            return
        if self._stream is not None:
            self._stream.close()
        self.sample_rate = sample_rate
        self._stream = sd.OutputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="float32",
            callback=self._callback,
            blocksize=1024,
        )
        self._stream.start()

    async def play(self, audio: np.ndarray, sample_rate: int | None = None) -> None:
        """Play audio — click-free with fade and silence padding."""
        sr = sample_rate or self.sample_rate
        self._playing = True
        self._interrupt.clear()
        self._done_event.clear()
        self._ensure_stream(sr)

        # Apply fade-in/out to prevent clicks
        audio = apply_fade(audio)

        # Enqueue audio in blocks
        block_size = 4096
        for i in range(0, len(audio), block_size):
            if self._interrupt.is_set():
                break
            self._audio_queue.put(audio[i : i + block_size])

        # Silence padding at the end — smooth transition to silence
        pad = np.zeros(SILENCE_PAD_SAMPLES, dtype=np.float32)
        self._audio_queue.put(pad)

        # Sentinel to signal done (stream stays open — no click)
        self._audio_queue.put(None)

        # Wait for playback to finish
        await asyncio.to_thread(self._done_event.wait)
        self._playing = False

    def stop(self) -> None:
        """Stop current playback (for barge-in)."""
        self._interrupt.set()
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break
        self._done_event.set()
        self._playing = False

    @property
    def is_playing(self) -> bool:
        return self._playing

    def close(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
