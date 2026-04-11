"""Microphone capture with ring buffer for continuous audio processing."""

from __future__ import annotations

import asyncio
from asyncio import QueueEmpty, QueueFull
import logging
from collections import deque

import numpy as np
import sounddevice as sd
import soxr

from jaris.config import AudioConfig

logger = logging.getLogger(__name__)


class AudioCapture:
    """Continuous mic capture that feeds 16kHz audio frames to consumers.

    Opens the mic at its native sample rate (usually 48kHz on Mac) and
    resamples to 16kHz on the fly. Frames are delivered at ~80ms intervals
    (1280 samples at 16kHz).
    """

    TARGET_SR = 16000  # All downstream models expect 16kHz

    def __init__(self, config: AudioConfig) -> None:
        self.config = config
        self._frame_queue: asyncio.Queue[np.ndarray] = asyncio.Queue(maxsize=500)
        self._stream: sd.InputStream | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._native_sr: int = 0
        self._resampler: soxr.ResampleStream | None = None
        self._muted = False  # Mute during playback to prevent self-capture
        # Ring buffer: keep last 30 seconds of 16kHz audio
        target_frame_samples = config.frame_samples  # 1280 at 16kHz
        max_frames = int(30 * self.TARGET_SR / target_frame_samples)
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

        raw = indata[:, 0].copy()

        # Resample from native rate to 16kHz if needed
        if self._resampler is not None:
            resampled = self._resampler.resample_chunk(raw)
        else:
            resampled = raw

        if len(resampled) == 0:
            return

        self._ring_buffer.append(resampled)
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._enqueue_frame, resampled)

    def _enqueue_frame(self, frame: np.ndarray) -> None:
        """Enqueue a frame, silently dropping if muted or queue full."""
        if self._muted:
            return  # Don't enqueue while JARIS is speaking
        try:
            self._frame_queue.put_nowait(frame)
        except QueueFull:
            pass

    def mute(self) -> None:
        """Mute mic input — call before JARIS speaks to prevent self-capture."""
        self._muted = True
        # Drain any queued frames so stale audio doesn't get processed
        while not self._frame_queue.empty():
            try:
                self._frame_queue.get_nowait()
            except QueueEmpty:
                break

    def unmute(self) -> None:
        """Unmute mic input — call after JARIS finishes speaking."""
        # Drain again to discard any audio captured during the tail of playback
        while not self._frame_queue.empty():
            try:
                self._frame_queue.get_nowait()
            except QueueEmpty:
                break
        self._muted = False

    async def start(self) -> None:
        """Start the audio capture stream."""
        self._loop = asyncio.get_running_loop()

        # Query the default input device's native sample rate
        dev_info = sd.query_devices(kind="input")
        self._native_sr = int(dev_info["default_samplerate"])

        # Set up resampler if native rate differs from target
        if self._native_sr != self.TARGET_SR:
            self._resampler = soxr.ResampleStream(
                self._native_sr,
                self.TARGET_SR,
                num_channels=1,
                dtype=np.float32,
            )
            logger.info(f"Resampling: {self._native_sr}Hz → {self.TARGET_SR}Hz")

        # Open stream at native rate with default blocksize (let CoreAudio choose)
        self._stream = sd.InputStream(
            samplerate=self._native_sr,
            channels=self.config.channels,
            dtype="float32",
            callback=self._audio_callback,
        )
        self._stream.start()
        logger.info(
            f"Audio capture started: native {self._native_sr}Hz, "
            f"output {self.TARGET_SR}Hz"
        )

    async def stop(self) -> None:
        """Stop the audio capture stream."""
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
            logger.info("Audio capture stopped")

    async def get_frame(self) -> np.ndarray:
        """Get the next audio frame (16kHz). Blocks until available."""
        return await self._frame_queue.get()

    def get_recent_audio(self, seconds: float) -> np.ndarray:
        """Get the last N seconds of 16kHz audio from the ring buffer."""
        samples_needed = int(seconds * self.TARGET_SR)
        frames = list(self._ring_buffer)
        if not frames:
            return np.array([], dtype=np.float32)
        audio = np.concatenate(frames)
        return audio[-samples_needed:]
