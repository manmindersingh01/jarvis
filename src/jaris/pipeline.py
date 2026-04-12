"""JARIS async pipeline — wires wake word, STT, brain, TTS, and playback together."""

from __future__ import annotations

import asyncio
import logging

import numpy as np

from jaris.audio.capture import AudioCapture
from jaris.audio.playback import AudioPlayer
from jaris.audio.vad import VoiceActivityDetector
from jaris.audio.wake_word import WakeWordDetector
from jaris.brain.agent import JarisBrain
from jaris.brain.prompt_builder import build_system_prompt
from jaris.config import JarisConfig
from jaris.memory.conversation import ConversationMemory
from jaris.memory.knowledge import KnowledgeBase
from jaris.memory.patterns import PatternTracker
from jaris.memory.store import VectorStore
from jaris.memory.tools import create_memory_server
from jaris.stt.transcriber import Transcriber
from jaris.tts.synthesizer import Synthesizer
from jaris.ui import websocket_server as ui_ws

logger = logging.getLogger(__name__)

import re

def _clean_for_speech(text: str) -> str:
    """Strip markdown, URLs, source references from text before TTS."""
    # Remove markdown bold/italic
    text = re.sub(r'\*+', '', text)
    # Remove URLs
    text = re.sub(r'https?://\S+', '', text)
    # Remove [link](url) markdown links
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    # Remove "Sources:" sections at the end
    text = re.sub(r'\n*Sources?:.*$', '', text, flags=re.DOTALL | re.IGNORECASE)
    # Remove bullet point markers
    text = re.sub(r'^[\s]*[-•]\s*', '', text, flags=re.MULTILINE)
    # Collapse multiple newlines into a space
    text = re.sub(r'\n+', ' ', text)
    # Collapse multiple spaces
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()

# How long to keep listening for follow-up after a response (seconds)
# 30s = conversation stays alive through long pauses, thinking, etc.
FOLLOWUP_TIMEOUT = 30.0
# How long to wait for initial speech after wake word
INITIAL_LISTEN_TIMEOUT = 15.0
# Minimum audio duration to bother transcribing (skip noise/pops)
MIN_AUDIO_SECONDS = 0.8


class JarisPipeline:
    """Orchestrates the full JARIS voice pipeline.

    Flow: Mic → Wake Word → [Conversation Loop: VAD+STT → Claude → TTS → Listen Again]
    """

    def __init__(self, config: JarisConfig) -> None:
        self.config = config
        self.capture = AudioCapture(config.audio)
        self.wake_word = WakeWordDetector(config.audio)
        self.vad = VoiceActivityDetector(config.audio)
        self.transcriber = Transcriber(config.stt)
        self.brain = JarisBrain(config)
        self.synthesizer = Synthesizer(config.tts)
        self.player = AudioPlayer(sample_rate=self.synthesizer.sample_rate)

        # Memory
        self.vector_store = VectorStore(config.memory.chroma_dir)
        self.knowledge = KnowledgeBase(config.memory.sqlite_path)
        self.conversation = ConversationMemory(self.vector_store)
        self.patterns = PatternTracker()

        self._running = False
        self._state: str = "idle"  # idle | listening | processing | speaking

    async def _set_state(self, state: str) -> None:
        """Update pipeline state and broadcast to UI clients."""
        self._state = state
        await ui_ws.broadcast_state(state)

    async def start(self) -> None:
        """Load all models and start the pipeline."""
        logger.info("Loading JARIS components...")

        # Load models (CPU-bound, do in threads)
        await asyncio.to_thread(self.wake_word.load)
        await asyncio.to_thread(self.vad.load)
        await asyncio.to_thread(self.transcriber.load)
        await asyncio.to_thread(self.synthesizer.load)

        # Load memory
        self.vector_store.load()
        self.knowledge.load()

        # Seed basic facts if knowledge base is empty
        if not self.knowledge.get_facts():
            self.knowledge.save_fact("personal", "name", "Manminder Singh", source="setup")
            self.knowledge.save_fact("personal", "role", "Software Engineer", source="setup")
            logger.info("Seeded initial knowledge base with user info")

        # Create memory MCP server so Claude can save/recall memories
        memory_server = create_memory_server(self.knowledge, self.vector_store)

        # Build MCP servers dict
        mcp_servers: dict = {"jaris-memory": memory_server}

        # Add Spotify MCP server if credentials are configured
        if self.config.spotify.client_id and self.config.spotify.client_secret:
            mcp_servers["spotify"] = {
                "command": "npx",
                "args": ["-y", "@darrenjaws/spotify-mcp"],
                "env": {
                    "SPOTIFY_CLIENT_ID": self.config.spotify.client_id,
                    "SPOTIFY_CLIENT_SECRET": self.config.spotify.client_secret,
                    "SPOTIFY_REDIRECT_URI": self.config.spotify.redirect_uri,
                },
            }
            logger.info("Spotify MCP server configured")
        else:
            logger.info("Spotify MCP server skipped (no credentials in config)")

        # Start brain with tools
        system_prompt = build_system_prompt(user_name="Manminder")
        await self.brain.start(system_prompt, mcp_servers=mcp_servers)

        # Start UI WebSocket server (non-blocking, desktop app connects here)
        await ui_ws.start_server()

        # Start audio capture
        await self.capture.start()

        self._running = True
        logger.info("All components loaded. JARIS is ready.")
        logger.info("Say 'Hey JARIS' to begin.")

    async def stop(self) -> None:
        """Stop the pipeline and clean up."""
        self._running = False
        await ui_ws.stop_server()
        await self.capture.stop()
        await self.brain.stop()
        self.player.stop()
        self.player.close()
        self.knowledge.close()
        logger.info("JARIS pipeline stopped")

    async def run(self) -> None:
        """Main pipeline loop."""
        await self.start()

        try:
            while self._running:
                await self._wake_word_loop()
        except asyncio.CancelledError:
            pass
        finally:
            await self.stop()

    async def _wake_word_loop(self) -> None:
        """Listen for wake word, then enter conversation mode."""
        await self._set_state("idle")

        # Wait for wake word
        while self._running:
            frame = await self.capture.get_frame()
            detected = await asyncio.to_thread(self.wake_word.process_frame, frame)
            if detected:
                logger.info("Wake word detected — listening...")
                await self._set_state("listening")
                break

        if not self._running:
            return

        # === Conversation mode ===
        # Keep listening after each response for follow-ups.
        # No need to say "Hey JARIS" again within 5 seconds.
        is_first_turn = True

        while self._running:
            timeout = INITIAL_LISTEN_TIMEOUT if is_first_turn else FOLLOWUP_TIMEOUT
            text = await self._listen_and_transcribe(timeout=timeout)

            if not text:
                if is_first_turn:
                    logger.info("No speech detected, returning to idle")
                else:
                    logger.info("No follow-up, returning to wake word mode")
                break

            is_first_turn = False
            logger.info(f"User said: {text}")
            await ui_ws.broadcast_user_text(text)

            await self._set_state("processing")
            await self._process_and_speak(text)

            # After speaking, keep listening for follow-up
            await self._set_state("listening")
            logger.info("Listening for follow-up...")

    async def _listen_and_transcribe(self, timeout: float = 10.0) -> str | None:
        """Listen for speech, detect end-of-speech, and transcribe."""
        self.vad.reset()

        start_time = asyncio.get_event_loop().time()

        while self._running:
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > timeout:
                return None

            frame = await self.capture.get_frame()

            # Barge-in: if user speaks while JARIS is playing, stop playback
            if self.player.is_playing and self.vad.is_speaking:
                self.player.stop()
                logger.info("Barge-in: stopped playback")

            speech_ended, audio = self.vad.process_frame(frame)
            if speech_ended and audio is not None:
                duration = len(audio) / self.config.audio.sample_rate

                # Skip very short captures — just noise/pops, not real speech
                if duration < MIN_AUDIO_SECONDS:
                    logger.debug(f"Skipping short audio ({duration:.1f}s < {MIN_AUDIO_SECONDS}s)")
                    self.vad.reset()
                    continue

                await self._set_state("processing")
                text = await self.transcriber.transcribe(audio)
                if text and text.strip():
                    return text.strip()

                # Empty transcription — keep listening, don't waste the timeout
                logger.debug("Empty transcription, continuing to listen")
                self.vad.reset()
                continue

        return None

    async def _process_and_speak(self, text: str) -> None:
        """Send text to Claude brain, synthesize full response, and play it."""
        await self._set_state("processing")

        # Record user turn in memory
        self.conversation.add_turn("user", text)
        self.patterns.record_interaction()

        # Inject ALL known facts (not search — just dump everything)
        all_facts = self.knowledge.get_facts()

        # Build conversation memory context
        memory_context = self.conversation.build_context(
            text, max_tokens=self.config.memory.context_tokens
        )

        # Build full prompt with all facts + conversation context
        full_memory = ""
        if all_facts:
            fact_lines = [f"  {f['key']}: {f['value']}" for f in all_facts]
            full_memory = "Known facts:\n" + "\n".join(fact_lines)
        if memory_context:
            full_memory += "\n\n" + memory_context

        try:
            # Get the full response from Claude (single call, no streaming)
            full_response = await self.brain.think(text, memory_context=full_memory)

            if not full_response:
                return

            # Clean for speech — strip any markdown/URLs that slipped through
            full_response = _clean_for_speech(full_response)
            logger.info(f"JARIS: {full_response}")
            await ui_ws.broadcast_jaris_text(full_response)

            # Single TTS call for the entire response — natural prosody, no gaps
            await self._set_state("speaking")
            self.capture.mute()

            try:
                audio = await self.synthesizer.synthesize(full_response)
                await self.player.play(audio, sample_rate=self.synthesizer.sample_rate)
            except Exception as e:
                logger.error(f"TTS/playback error: {e}")

            self.capture.unmute()

            # Record in memory
            self.conversation.add_turn("assistant", full_response)

        except Exception as e:
            logger.error(f"Brain error: {e}")
            self.capture.mute()
            try:
                audio = await self.synthesizer.synthesize("Sorry, I encountered an error.")
                await self.player.play(audio, sample_rate=self.synthesizer.sample_rate)
            except Exception:
                pass
            finally:
                self.capture.unmute()

        await self._set_state("idle")
