"""Text-to-speech synthesis — Azure OpenAI, edge-tts, macOS native, or Chatterbox."""

from __future__ import annotations

import asyncio
import io
import logging
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from jaris.config import TTSConfig

logger = logging.getLogger(__name__)

AZURE_TTS_SR = 24000  # Azure OpenAI TTS outputs 24kHz PCM
EDGE_TTS_SR = 24000
MACOS_TTS_SR = 22050
CHATTERBOX_SR = 24000

# Sentence boundary pattern for inserting natural pauses
_SENTENCE_END = re.compile(r'(?<=[.!?;:—])\s+')


def _slow_down_audio(audio: np.ndarray, rate: float, sr: int) -> np.ndarray:
    """Time-stretch audio to play slower without changing pitch.

    Args:
        audio: float32 audio array.
        rate: Stretch factor. < 1.0 = slower. E.g. 0.85 = 85% speed.
        sr: Sample rate (needed for librosa).

    Returns:
        Slowed audio as float32 numpy array.
    """
    if rate >= 1.0:
        return audio
    try:
        import librosa
        stretched = librosa.effects.time_stretch(audio, rate=rate)
        return stretched.astype(np.float32)
    except ImportError:
        logger.warning("librosa not installed — falling back to sample-rate trick (pitch will shift)")
        # Fallback: resample to fake a lower playback rate.
        # This changes pitch but is zero-dependency.
        from scipy.signal import resample
        new_length = int(len(audio) / rate)
        return resample(audio, new_length).astype(np.float32)


def _add_sentence_pauses(audio: np.ndarray, text: str, sr: int,
                         pause_ms: int = 180) -> np.ndarray:
    """Insert brief silence between sentences for natural breathing room.

    Splits the audio proportionally by sentence boundaries in the text,
    then inserts a short silence gap between each segment.
    """
    sentences = _SENTENCE_END.split(text.strip())
    if len(sentences) <= 1:
        return audio

    # Estimate split points proportional to character count
    char_counts = [len(s) for s in sentences]
    total_chars = sum(char_counts)
    if total_chars == 0:
        return audio

    pause_samples = int(sr * pause_ms / 1000)
    pause = np.zeros(pause_samples, dtype=np.float32)

    segments = []
    offset = 0
    for i, count in enumerate(char_counts):
        frac = count / total_chars
        end = offset + int(frac * len(audio))
        if i == len(char_counts) - 1:
            end = len(audio)
        segments.append(audio[offset:end])
        if i < len(char_counts) - 1:
            segments.append(pause)
        offset = end

    return np.concatenate(segments)


class Synthesizer:
    """TTS with four engines:
    - 'azure' (default): Azure OpenAI TTS, onyx voice, ~500ms, streaming PCM.
    - 'edge': Microsoft neural TTS, free, no API key, ~500ms.
    - 'macos': instant via macOS `say` command. Fast but robotic.
    - 'chatterbox': voice clone, slow (~15s per sentence on MacBook Air).
    """

    def __init__(self, config: TTSConfig) -> None:
        self.config = config
        self._chatterbox_model = None
        self._voice_reference: str | None = None
        self._azure_client = None
        self.sample_rate = AZURE_TTS_SR

    def load(self) -> None:
        """Load TTS engine."""
        if self.config.engine == "azure":
            self.sample_rate = AZURE_TTS_SR
            if not self.config.azure_api_key or not self.config.azure_endpoint:
                logger.warning("Azure TTS: missing endpoint or AZURE_OPENAI_API_KEY, falling back to edge-tts")
                self.config.engine = "edge"
                self.sample_rate = EDGE_TTS_SR
                logger.info(f"Using edge-tts (voice: {self.config.edge_voice}) — free fallback")
                return
            # Lazy-init the client on first use
            logger.info(f"Using Azure OpenAI TTS (voice: {self.config.azure_voice}, deployment: {self.config.azure_deployment})")
            return

        if self.config.engine == "edge":
            self.sample_rate = EDGE_TTS_SR
            logger.info(f"Using edge-tts (voice: {self.config.edge_voice}) — neural TTS, free")
            return

        if self.config.engine == "macos":
            self.sample_rate = MACOS_TTS_SR
            logger.info(f"Using macOS TTS (voice: {self.config.macos_voice})")
            return

        if self.config.engine == "chatterbox":
            self.sample_rate = CHATTERBOX_SR
            self._load_chatterbox()
            return

        logger.warning(f"Unknown TTS engine '{self.config.engine}', falling back to edge-tts")
        self.config.engine = "edge"
        self.sample_rate = EDGE_TTS_SR

    def _get_azure_url(self) -> str:
        """Build the Azure TTS API URL."""
        base = self.config.azure_endpoint.rstrip("/")
        return (
            f"{base}/openai/deployments/{self.config.azure_deployment}"
            f"/audio/speech?api-version={self.config.azure_api_version}"
        )

    def _load_chatterbox(self) -> None:
        import torch
        import perth

        if perth.PerthImplicitWatermarker is None:
            perth.PerthImplicitWatermarker = perth.DummyWatermarker

        from chatterbox.tts import ChatterboxTTS

        device = "mps" if torch.backends.mps.is_available() else "cpu"
        logger.info(f"Loading Chatterbox TTS on {device}...")
        self._chatterbox_model = ChatterboxTTS.from_pretrained(device=device)
        logger.info("Chatterbox TTS loaded")

        ref_path = Path(self.config.voice_reference)
        if ref_path.exists():
            self._voice_reference = str(ref_path)

    async def _synthesize_azure(self, text: str) -> np.ndarray:
        """Synthesize using Azure OpenAI TTS — PCM output via REST.

        Uses the API speed parameter for pacing, plus light post-processing
        to add natural pauses between sentences.
        """
        import aiohttp

        url = self._get_azure_url()
        headers = {
            "api-key": self.config.azure_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "model": "tts-1",
            "input": text,
            "voice": self.config.azure_voice,
            "response_format": "pcm",
            "speed": self.config.azure_speed,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        raise RuntimeError(f"Azure TTS {resp.status}: {error_text[:200]}")
                    pcm_bytes = await resp.read()

            pcm_array = np.frombuffer(pcm_bytes, dtype=np.int16)
            audio = pcm_array.astype(np.float32) / 32768.0
            self.sample_rate = AZURE_TTS_SR

            # Add natural pauses between sentences
            audio = _add_sentence_pauses(audio, text, AZURE_TTS_SR, pause_ms=200)

            return audio

        except Exception as e:
            logger.error(f"Azure TTS failed: {e}, falling back to edge-tts")
            return await self._synthesize_edge(text)

    async def _synthesize_edge(self, text: str) -> np.ndarray:
        """Synthesize using edge-tts — great quality, free, ~500ms."""
        import edge_tts

        communicate = edge_tts.Communicate(text, self.config.edge_voice)

        audio_bytes = b""
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_bytes += chunk["data"]

        if not audio_bytes:
            logger.warning("edge-tts returned no audio, falling back to macOS")
            return await asyncio.to_thread(self._synthesize_macos, text)

        audio, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

        self.sample_rate = sr
        return audio

    def _synthesize_macos(self, text: str) -> np.ndarray:
        with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as f:
            tmp_path = f.name

        try:
            subprocess.run(
                ["say", "-v", self.config.macos_voice, "-o", tmp_path, text],
                check=True,
                capture_output=True,
            )
            audio, sr = sf.read(tmp_path, dtype="float32")
            if audio.ndim > 1:
                audio = audio.mean(axis=1)
            self.sample_rate = sr
            return audio
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def _synthesize_chatterbox(self, text: str) -> np.ndarray:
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

    async def synthesize(self, text: str) -> np.ndarray:
        """Synthesize speech from text.

        Returns:
            Audio as float32 numpy array.
        """
        if self.config.engine == "azure":
            return await self._synthesize_azure(text)
        elif self.config.engine == "edge":
            return await self._synthesize_edge(text)
        elif self.config.engine == "macos":
            return await asyncio.to_thread(self._synthesize_macos, text)
        elif self.config.engine == "chatterbox":
            return await asyncio.to_thread(self._synthesize_chatterbox, text)
        else:
            return await self._synthesize_azure(text)
