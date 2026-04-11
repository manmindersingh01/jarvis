"""JARIS entry point."""

from __future__ import annotations

import asyncio
import logging
import sys

from jaris.config import load_config

logger = logging.getLogger("jaris")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )


async def run() -> None:
    config = load_config()
    logger.info("JARIS v0.1.0 starting...")
    logger.info(f"Claude model: {config.claude.model}")
    logger.info(f"TTS engine: {config.tts.engine}")
    logger.info(f"STT model: {config.stt.model}")

    # Pipeline will be wired here in Step 6
    logger.info("JARIS is ready. Say 'Hey JARIS' to begin.")

    # Keep alive until interrupted
    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        pass


def main() -> None:
    setup_logging()
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        logger.info("JARIS shutting down. Goodbye.")
        sys.exit(0)


if __name__ == "__main__":
    main()
