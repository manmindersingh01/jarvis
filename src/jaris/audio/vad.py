"""Voice Activity Detection using silero-vad."""

from __future__ import annotations

import logging
import time

import numpy as np
import torch

from jaris.config import AudioConfig

logger = logging.getLogger(__name__)


class VoiceActivityDetector:
    """Detects speech start/end to know when the user is done talking."""

    def __init__(self, config: AudioConfig) -> None:
        self.config = config
        self.silence_timeout_s = config.silence_timeout_ms / 1000.0
        self._model: torch.jit.ScriptModule | None = None
        self._is_speaking = False
        self._silence_start: float | None = None
        self._audio_buffer: list[np.ndarray] = []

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
        self._silence_start = None
        self._audio_buffer.clear()
        if self._model is not None:
            self._model.reset_states()

    def process_frame(self, frame: np.ndarray) -> tuple[bool, np.ndarray | None]:
        """Process an audio frame and detect end-of-speech.

        Args:
            frame: Audio frame as float32 numpy array.

        Returns:
            Tuple of (speech_ended, accumulated_audio).
            speech_ended is True when the user has stopped speaking.
            accumulated_audio contains all speech audio when speech_ended is True.
        """
        if self._model is None:
            raise RuntimeError("VAD model not loaded. Call load() first.")

        # Silero VAD expects 512 samples at 16kHz (32ms chunks)
        # We get 1280 samples (80ms), so process in chunks
        chunk_size = 512
        for i in range(0, len(frame), chunk_size):
            chunk = frame[i : i + chunk_size]
            if len(chunk) < chunk_size:
                # Pad short chunk
                chunk = np.pad(chunk, (0, chunk_size - len(chunk)))

            tensor = torch.from_numpy(chunk).float()
            speech_prob = self._model(tensor, self.config.sample_rate).item()

            is_speech = speech_prob > 0.5

            if is_speech:
                self._is_speaking = True
                self._silence_start = None
            elif self._is_speaking:
                # Was speaking, now silence
                if self._silence_start is None:
                    self._silence_start = time.monotonic()

        # Always buffer audio while in active listening
        self._audio_buffer.append(frame)

        # Check if silence timeout reached
        if (
            self._is_speaking
            and self._silence_start is not None
            and (time.monotonic() - self._silence_start) >= self.silence_timeout_s
        ):
            # Speech ended — return accumulated audio
            audio = np.concatenate(self._audio_buffer)
            logger.info(f"Speech ended. Captured {len(audio)/self.config.sample_rate:.1f}s of audio")
            self.reset()
            return True, audio

        return False, None

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking
