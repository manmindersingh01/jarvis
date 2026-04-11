"""Wake word detection using OpenWakeWord."""

from __future__ import annotations

import logging

import numpy as np
from openwakeword import Model as OWWModel

from jaris.config import AudioConfig

logger = logging.getLogger(__name__)


class WakeWordDetector:
    """Detects 'Hey JARIS' wake word using OpenWakeWord's hey_jarvis model."""

    def __init__(self, config: AudioConfig) -> None:
        self.config = config
        self.threshold = config.wake_word_threshold
        self._model: OWWModel | None = None
        self.model_name = "hey_jarvis"

    def load(self) -> None:
        """Load the wake word model."""
        self._model = OWWModel(
            wakeword_models=[self.model_name],
            inference_framework="onnx",
        )
        logger.info(f"Wake word model loaded: {self.model_name} (threshold={self.threshold})")

    def process_frame(self, frame: np.ndarray) -> bool:
        """Process an audio frame and return True if wake word detected.

        Args:
            frame: Audio frame as float32 numpy array (values in [-1, 1]).

        Returns:
            True if the wake word was detected above threshold.
        """
        if self._model is None:
            raise RuntimeError("Wake word model not loaded. Call load() first.")

        # OpenWakeWord expects int16 samples
        audio_int16 = (frame * 32767).astype(np.int16)
        scores = self._model.predict(audio_int16)
        score = scores.get(self.model_name, 0.0)

        if score >= self.threshold:
            logger.info(f"Wake word detected! Score: {score:.3f}")
            self._model.reset()
            return True

        return False

    def reset(self) -> None:
        """Reset the model state after detection."""
        if self._model is not None:
            self._model.reset()
