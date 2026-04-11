"""Text-to-speech synthesis using Chatterbox TTS with voice cloning."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import numpy as np
import torch

from jaris.config import TTSConfig

logger = logging.getLogger(__name__)

# Chatterbox output sample rate
CHATTERBOX_SR = 24000


class Synthesizer:
    """Synthesizes speech from text using Chatterbox TTS with JARVIS voice clone."""

    def __init__(self, config: TTSConfig) -> None:
        self.config = config
        self.sample_rate = CHATTERBOX_SR
        self._model = None
        self._voice_reference: str | None = None

    def load(self) -> None:
        """Load the Chatterbox TTS model. Downloads on first run."""
        if self.config.engine != "chatterbox":
            logger.info(f"TTS engine '{self.config.engine}' — Chatterbox not loaded")
            return

        # Patch: resemble-perth watermarker fails to build on macOS ARM.
        # Replace with DummyWatermarker — watermarking is irrelevant for personal use.
        import perth
        if perth.PerthImplicitWatermarker is None:
            logger.info("Patching Chatterbox: using DummyWatermarker (perth native ext unavailable)")
            perth.PerthImplicitWatermarker = perth.DummyWatermarker

        from chatterbox.tts import ChatterboxTTS

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        logger.info(f"Loading Chatterbox TTS model on {device} (this may take a moment)...")
        self._model = ChatterboxTTS.from_pretrained(device=device)
        logger.info("Chatterbox TTS model loaded")

        # Set voice reference if available
        ref_path = Path(self.config.voice_reference)
        if ref_path.exists():
            self._voice_reference = str(ref_path)
            logger.info(f"Voice reference loaded: {ref_path}")
        else:
            logger.warning(
                f"Voice reference not found: {ref_path}. "
                "Using default voice. Add a WAV file to enable JARVIS voice clone."
            )

    def _synthesize_sync(self, text: str) -> np.ndarray:
        """Synchronous synthesis — runs in thread pool."""
        if self._model is None:
            raise RuntimeError("TTS model not loaded. Call load() first.")

        wav = self._model.generate(
            text=text,
            audio_prompt_path=self._voice_reference,
            exaggeration=0.3,  # Lower for more natural, less dramatic
            cfg_weight=0.5,
            temperature=0.8,
        )

        # Convert torch tensor to numpy
        if isinstance(wav, torch.Tensor):
            wav = wav.squeeze().cpu().numpy()

        # Normalize to [-1, 1]
        if wav.max() > 1.0 or wav.min() < -1.0:
            wav = wav / max(abs(wav.max()), abs(wav.min()))

        return wav.astype(np.float32)

    async def synthesize(self, text: str) -> np.ndarray:
        """Synthesize speech from text. Runs in thread pool to avoid blocking.

        Args:
            text: Text to synthesize.

        Returns:
            Audio as float32 numpy array at 24kHz.
        """
        return await asyncio.to_thread(self._synthesize_sync, text)
