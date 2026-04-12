"""Voice Activity Detection using silero-vad."""

from __future__ import annotations

import logging
import time
from collections import deque

import numpy as np
import torch

from jaris.config import AudioConfig

logger = logging.getLogger(__name__)


class VoiceActivityDetector:
    """Detects speech start/end to know when the user is done talking.

    Only buffers audio from when speech actually starts (with a small pre-buffer),
    not from when listening begins. This prevents capturing long silences.
    """

    def __init__(self, config: AudioConfig) -> None:
        self.config = config
        self.silence_timeout_s = config.silence_timeout_ms / 1000.0
        self._model: torch.jit.ScriptModule | None = None
        self._is_speaking = False
        self._speech_started = False
        self._silence_start: float | None = None
        self._audio_buffer: list[np.ndarray] = []
        # Pre-buffer: keep last ~300ms of audio before speech starts
        # so we don't clip the beginning of words
        pre_buffer_frames = max(1, int(0.3 * config.sample_rate / max(config.frame_samples, 1)))
        self._pre_buffer: deque[np.ndarray] = deque(maxlen=pre_buffer_frames)

    def load(self) -> None:
        """Load the silero VAD model."""
        self._model, _ = torch.hub.load(
            repo_or_dir="snakers4/silero-vad",
            model="silero_vad",
            trust_repo=True,
        )
        logger.info("Silero VAD model loaded")

    def reset(self) -> None:
        """Reset VAD state for a new listening session."""
        self._is_speaking = False
        self._speech_started = False
        self._silence_start = None
        self._audio_buffer.clear()
        self._pre_buffer.clear()
        if self._model is not None:
            self._model.reset_states()

    def process_frame(self, frame: np.ndarray) -> tuple[bool, np.ndarray | None]:
        """Process an audio frame and detect end-of-speech.

        Returns:
            Tuple of (speech_ended, accumulated_audio).
            speech_ended is True when the user has stopped speaking.
            accumulated_audio contains only the speech audio (not leading silence).
        """
        if self._model is None:
            raise RuntimeError("VAD model not loaded. Call load() first.")

        # Energy gate: reject quiet audio (background music, fan noise)
        # Someone speaking into the mic has RMS > 0.02, background music is < 0.01
        rms = np.sqrt(np.mean(frame ** 2))
        if rms < 0.015:
            # Too quiet to be direct speech — skip VAD entirely
            if not self._speech_started:
                self._pre_buffer.append(frame)
            return False, None

        # Check if this frame contains speech
        chunk_size = 512
        frame_has_speech = False
        for i in range(0, len(frame), chunk_size):
            chunk = frame[i : i + chunk_size]
            if len(chunk) < chunk_size:
                chunk = np.pad(chunk, (0, chunk_size - len(chunk)))
            tensor = torch.from_numpy(chunk).float()
            speech_prob = self._model(tensor, self.config.sample_rate).item()
            if speech_prob > 0.6:  # Higher threshold: filters music/noise
                frame_has_speech = True

        if frame_has_speech:
            if not self._speech_started:
                # Speech just started — include pre-buffer so we don't clip the start
                self._speech_started = True
                self._audio_buffer.extend(self._pre_buffer)
                self._pre_buffer.clear()
                logger.debug("Speech started")

            self._is_speaking = True
            self._silence_start = None
            self._audio_buffer.append(frame)

        elif self._speech_started:
            # We're in a speech region but this frame is silent
            self._audio_buffer.append(frame)

            if self._is_speaking:
                self._is_speaking = False
                self._silence_start = time.monotonic()

            # Check if silence timeout reached
            if (
                self._silence_start is not None
                and (time.monotonic() - self._silence_start) >= self.silence_timeout_s
            ):
                audio = np.concatenate(self._audio_buffer)
                duration = len(audio) / self.config.sample_rate
                logger.info(f"Speech ended. Captured {duration:.1f}s of audio")
                self.reset()
                return True, audio

        else:
            # No speech yet — keep pre-buffering
            self._pre_buffer.append(frame)

        return False, None

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking
