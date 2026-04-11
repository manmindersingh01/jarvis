"""JARIS entry point."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

from jaris.config import load_config

logger = logging.getLogger("jaris")

BANNER = r"""
     ██╗ █████╗ ██████╗ ██╗███████╗
     ██║██╔══██╗██╔══██╗██║██╔════╝
     ██║███████║██████╔╝██║███████╗
██   ██║██╔══██║██╔══██╗██║╚════██║
╚█████╔╝██║  ██║██║  ██║██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝╚══════╝
  Personal AI Assistant v0.1.0
"""


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)


def check_prerequisites() -> bool:
    """Check that required setup is done before starting."""
    ok = True

    # Check Claude Code CLI is available (uses Max plan auth, no API key needed)
    import shutil
    if not shutil.which("claude"):
        logger.error(
            "Claude Code CLI not found. Install it first: "
            "https://claude.ai/claude-code"
        )
        ok = False

    # Check data directories exist
    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)
    (data_dir / "voices").mkdir(exist_ok=True)
    (data_dir / "models").mkdir(exist_ok=True)

    # Check voice reference (warn, don't fail)
    voice_ref = data_dir / "voices" / "jarvis_reference.wav"
    if not voice_ref.exists():
        logger.warning(
            "No voice reference file found at data/voices/jarvis_reference.wav. "
            "JARIS will use the default Chatterbox voice. "
            "Add a 5-10 second WAV clip to enable JARVIS voice cloning."
        )

    return ok


async def run() -> None:
    from jaris.pipeline import JarisPipeline

    config = load_config()

    print(BANNER)
    logger.info(f"Claude model: {config.claude.model}")
    logger.info(f"TTS engine:   {config.tts.engine}")
    logger.info(f"STT model:    {config.stt.model}")
    logger.info("---")

    pipeline = JarisPipeline(config)
    await pipeline.run()


def main() -> None:
    setup_logging()

    if not check_prerequisites():
        sys.exit(1)

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print()  # Clean line after ^C
        logger.info("JARIS shutting down. Goodbye, sir.")
        sys.exit(0)


if __name__ == "__main__":
    main()
