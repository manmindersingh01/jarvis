"""Audio playback — click-free persistent output stream."""

from __future__ import annotations

import asyncio
import logging
import queue
import threading

import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)

CROSSFADE_SAMPLES = 120  # 5ms at 24kHz


def crossfade(a: np.ndarray, b: np.ndarray, n: int = CROSSFADE_SAMPLES) -> np.ndarray:
    """Concatenate two audio arrays with crossfade to eliminate clicks."""
    if len(a) < n or len(b) < n:
        return np.concatenate([a, b])
    fade_out = np.linspace(1.0, 0.0, n, dtype=np.float32)
    fade_in = np.linspace(0.0, 1.0, n, dtype=np.float32)
    overlap = a[-n:] * fade_out + b[:n] * fade_in
    return np.concatenate([a[:-n], overlap, b[n:]])


class AudioPlayer:
    """Plays audio through a persistent output stream — no clicks between chunks."""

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
                outdata[filled:, 0] = 0.0
                return

            if chunk is None:
                outdata[filled:, 0] = 0.0
                self._done_event.set()
                raise sd.CallbackStop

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
        """Play audio through persistent stream — no clicks."""
        sr = sample_rate or self.sample_rate
        self._playing = True
        self._interrupt.clear()
        self._done_event.clear()
        self._ensure_stream(sr)

        # Enqueue audio in blocks
        block_size = 4096
        for i in range(0, len(audio), block_size):
            if self._interrupt.is_set():
                break
            self._audio_queue.put(audio[i : i + block_size])

        # Sentinel to signal end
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
            self._stream.close()
            self._stream = None
