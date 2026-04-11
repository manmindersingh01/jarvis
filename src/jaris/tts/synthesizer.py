"""Text-to-speech synthesis — macOS native (fast) or Chatterbox (high quality)."""

from __future__ import annotations

import asyncio
import logging
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from jaris.config import TTSConfig

logger = logging.getLogger(__name__)

# macOS say command outputs AIFF at 22050Hz by default
MACOS_TTS_SR = 22050
# Chatterbox outputs at 24000Hz
CHATTERBOX_SR = 24000


class Synthesizer:
    """TTS with two engines:
    - 'macos' (default): instant via macOS `say` command. Daniel voice = British JARVIS.
    - 'chatterbox': high-quality voice clone, but slow (~15s per sentence on MacBook Air).
    """

    def __init__(self, config: TTSConfig) -> None:
        self.config = config
        self._chatterbox_model = None
        self._voice_reference: str | None = None

        # Set sample rate based on engine
        if config.engine == "chatterbox":
            self.sample_rate = CHATTERBOX_SR
        else:
            self.sample_rate = MACOS_TTS_SR

    def load(self) -> None:
        """Load TTS engine."""
        if self.config.engine == "macos":
            # macOS say command needs no loading — it's built in
            voice = self.config.macos_voice
            logger.info(f"Using macOS TTS (voice: {voice}) — instant synthesis")
            return

        if self.config.engine == "chatterbox":
            self._load_chatterbox()
            return

        logger.warning(f"Unknown TTS engine '{self.config.engine}', falling back to macOS")
        self.config.engine = "macos"
        self.sample_rate = MACOS_TTS_SR

    def _load_chatterbox(self) -> None:
        """Load the Chatterbox model (slow, high quality)."""
        import torch
        import perth

        if perth.PerthImplicitWatermarker is None:
            logger.info("Patching Chatterbox: using DummyWatermarker (perth native ext unavailable)")
            perth.PerthImplicitWatermarker = perth.DummyWatermarker

        from chatterbox.tts import ChatterboxTTS

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        logger.info(f"Loading Chatterbox TTS on {device} (this may take a moment)...")
        self._chatterbox_model = ChatterboxTTS.from_pretrained(device=device)
        logger.info("Chatterbox TTS loaded")

        ref_path = Path(self.config.voice_reference)
        if ref_path.exists():
            self._voice_reference = str(ref_path)
            logger.info(f"Voice reference: {ref_path}")
        else:
            logger.warning(f"No voice reference at {ref_path} — using default voice")

    def _synthesize_macos(self, text: str) -> np.ndarray:
        """Synthesize using macOS `say` command — instant."""
        with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as f:
            tmp_path = f.name

        try:
            subprocess.run(
                ["say", "-v", self.config.macos_voice, "-o", tmp_path, text],
                check=True,
                capture_output=True,
            )
            audio, sr = sf.read(tmp_path, dtype="float32")

            # Convert stereo to mono if needed
            if audio.ndim > 1:
                audio = audio.mean(axis=1)

            self.sample_rate = sr
            return audio
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def _synthesize_chatterbox(self, text: str) -> np.ndarray:
        """Synthesize using Chatterbox — slow but high quality."""
        import torch

        if self._chatterbox_model is None:
            raise RuntimeError("Chatterbox not loaded")

        wav = self._chatterbox_model.generate(
            text=text,
            audio_prompt_path=self._voice_reference,
            exaggeration=0.3,
            cfg_weight=0.5,
            temperature=0.8,
        )

        if isinstance(wav, torch.Tensor):
            wav = wav.squeeze().cpu().numpy()

        if wav.max() > 1.0 or wav.min() < -1.0:
            wav = wav / max(abs(wav.max()), abs(wav.min()))

        return wav.astype(np.float32)

    def _synthesize_sync(self, text: str) -> np.ndarray:
        """Synchronous synthesis — dispatches to the active engine."""
        if self.config.engine == "macos":
            return self._synthesize_macos(text)
        elif self.config.engine == "chatterbox":
            return self._synthesize_chatterbox(text)
        else:
            return self._synthesize_macos(text)

    async def synthesize(self, text: str) -> np.ndarray:
        """Synthesize speech from text. Runs in thread pool.

        Returns:
            Audio as float32 numpy array.
        """
        return await asyncio.to_thread(self._synthesize_sync, text)
