"""Microphone capture with ring buffer for continuous audio processing."""

from __future__ import annotations

import asyncio
import logging
from collections import deque

import numpy as np
import sounddevice as sd

from jaris.config import AudioConfig

logger = logging.getLogger(__name__)


class AudioCapture:
    """Continuous mic capture that feeds audio frames to consumers."""

    def __init__(self, config: AudioConfig) -> None:
        self.config = config
        self._frame_queue: asyncio.Queue[np.ndarray] = asyncio.Queue(maxsize=100)
        self._stream: sd.InputStream | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        # Ring buffer: keep last 30 seconds of audio for context
        max_frames = int(30 * config.sample_rate / config.frame_samples)
        self._ring_buffer: deque[np.ndarray] = deque(maxlen=max_frames)

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice from audio thread — must be fast."""
        if status:
            logger.warning(f"Audio capture status: {status}")
        # Copy the data (sounddevice reuses the buffer)
        frame = indata[:, 0].copy()
        self._ring_buffer.append(frame)
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._frame_queue.put_nowait, frame)

    async def start(self) -> None:
        """Start the audio capture stream."""
        self._loop = asyncio.get_running_loop()
        self._stream = sd.InputStream(
            samplerate=self.config.sample_rate,
            channels=self.config.channels,
            dtype="float32",
            blocksize=self.config.frame_samples,
            callback=self._audio_callback,
        )
        self._stream.start()
        logger.info(
            f"Audio capture started: {self.config.sample_rate}Hz, "
            f"{self.config.frame_samples} samples/frame "
            f"({self.config.frame_duration_ms}ms)"
        )

    async def stop(self) -> None:
        """Stop the audio capture stream."""
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
            logger.info("Audio capture stopped")

    async def get_frame(self) -> np.ndarray:
        """Get the next audio frame. Blocks until available."""
        return await self._frame_queue.get()

    def get_recent_audio(self, seconds: float) -> np.ndarray:
        """Get the last N seconds of audio from the ring buffer."""
        frames_needed = int(seconds * self.config.sample_rate / self.config.frame_samples)
        frames = list(self._ring_buffer)[-frames_needed:]
        if not frames:
            return np.array([], dtype=np.float32)
        return np.concatenate(frames)
