"""Configuration management for JARIS."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class ClaudeConfig:
    model: str = "claude-sonnet-4-6"
    max_turns_per_request: int = 10
    max_budget_per_request: float = 1.00


@dataclass
class AudioConfig:
    sample_rate: int = 16000
    channels: int = 1
    frame_duration_ms: int = 80
    wake_word_threshold: float = 0.5
    silence_timeout_ms: int = 500

    @property
    def frame_samples(self) -> int:
        return int(self.sample_rate * self.frame_duration_ms / 1000)


@dataclass
class STTConfig:
    model: str = "base.en"  # English-only, fast on CPU. "large-v3-turbo" for accuracy.
    language: str = "en"
    device: str = "cpu"
    compute_type: str = "int8"


@dataclass
class TTSConfig:
    engine: str = "azure"  # "azure", "edge" (free), "macos" (instant), "chatterbox" (voice clone)
    # Azure OpenAI TTS
    azure_endpoint: str = ""
    azure_api_key: str = ""
    azure_deployment: str = "tts"
    azure_voice: str = "onyx"  # deep, authoritative — closest to JARVIS
    azure_speed: float = 0.85  # slightly slower for clarity (1.0 = default, 0.25-4.0 range)
    azure_api_version: str = "2025-03-01-preview"
    # Edge TTS (free fallback)
    edge_voice: str = "en-GB-RyanNeural"
    macos_voice: str = "Daniel"
    voice_reference: str = "data/voices/jarvis_reference.wav"


@dataclass
class MemoryConfig:
    context_tokens: int = 2000
    conversation_retention_hours: int = 24
    chroma_dir: str = "data/chroma"
    sqlite_path: str = "data/jaris.db"


@dataclass
class SpotifyConfig:
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = "http://127.0.0.1:3000/callback"


@dataclass
class JarisConfig:
    claude: ClaudeConfig = field(default_factory=ClaudeConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    spotify: SpotifyConfig = field(default_factory=SpotifyConfig)
    project_dir: Path = field(default_factory=lambda: Path.cwd())


def load_config(config_path: str | Path | None = None) -> JarisConfig:
    """Load config from YAML file, overridden by environment variables."""
    config = JarisConfig()

    # Load from YAML if exists
    if config_path is None:
        config_path = Path.cwd() / "config.yaml"
    config_path = Path(config_path)

    if config_path.exists():
        with open(config_path) as f:
            raw = yaml.safe_load(f) or {}

        if "claude" in raw:
            for k, v in raw["claude"].items():
                if hasattr(config.claude, k):
                    setattr(config.claude, k, v)
        if "audio" in raw:
            for k, v in raw["audio"].items():
                if hasattr(config.audio, k):
                    setattr(config.audio, k, v)
        if "stt" in raw:
            for k, v in raw["stt"].items():
                if hasattr(config.stt, k):
                    setattr(config.stt, k, v)
        if "tts" in raw:
            for k, v in raw["tts"].items():
                if hasattr(config.tts, k):
                    setattr(config.tts, k, v)
        if "memory" in raw:
            for k, v in raw["memory"].items():
                if hasattr(config.memory, k):
                    setattr(config.memory, k, v)
        if "spotify" in raw:
            for k, v in raw["spotify"].items():
                if hasattr(config.spotify, k):
                    setattr(config.spotify, k, v)

    # Environment variable overrides
    config.claude.model = os.environ.get(
        "JARIS_CLAUDE_MODEL", config.claude.model
    )
    config.tts.engine = os.environ.get(
        "JARIS_TTS_ENGINE", config.tts.engine
    )
    # Only use env vars as fallback if config.yaml didn't set them
    if not config.tts.azure_endpoint:
        config.tts.azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
    if not config.tts.azure_api_key:
        config.tts.azure_api_key = os.environ.get("AZURE_OPENAI_API_KEY", "")

    # Spotify env var overrides
    if not config.spotify.client_id:
        config.spotify.client_id = os.environ.get("SPOTIFY_CLIENT_ID", "")
    if not config.spotify.client_secret:
        config.spotify.client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
    if not config.spotify.redirect_uri:
        config.spotify.redirect_uri = os.environ.get(
            "SPOTIFY_REDIRECT_URI", "http://127.0.0.1:3000/callback"
        )

    config.project_dir = config_path.parent

    return config
