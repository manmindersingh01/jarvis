"""Claude Agent SDK integration — JARIS's brain."""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import AsyncIterator

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    StreamEvent,
)
from claude_agent_sdk.types import McpSdkServerConfig

from jaris.config import JarisConfig

logger = logging.getLogger(__name__)

# Sentence boundary pattern for streaming TTS
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


class JarisBrain:
    """Wraps Claude Agent SDK to provide JARIS's reasoning capabilities."""

    def __init__(self, config: JarisConfig) -> None:
        self.config = config
        self._client: ClaudeSDKClient | None = None
        self._system_prompt: str = ""

    async def start(
        self,
        system_prompt: str,
        mcp_servers: dict[str, McpSdkServerConfig] | None = None,
    ) -> None:
        """Initialize the Claude Agent SDK client."""
        self._system_prompt = system_prompt

        options = ClaudeAgentOptions(
            model=self.config.claude.model,
            allowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"],
            permission_mode="bypassPermissions",
            max_turns=self.config.claude.max_turns_per_request,
            max_budget_usd=self.config.claude.max_budget_per_request,
            include_partial_messages=True,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            mcp_servers=mcp_servers or {},
        )

        self._client = ClaudeSDKClient(options=options)
        await self._client.connect()
        logger.info(f"JARIS brain connected (model={self.config.claude.model})")

    async def stop(self) -> None:
        """Disconnect the Claude Agent SDK client."""
        if self._client is not None:
            await self._client.disconnect()
            self._client = None
            logger.info("JARIS brain disconnected")

    async def think(self, user_input: str, memory_context: str = "") -> AsyncIterator[str]:
        """Send user input to Claude and yield response sentences for TTS.

        Streams Claude's response and yields complete sentences as they form,
        enabling sentence-level TTS synthesis for low latency.

        Args:
            user_input: Transcribed user speech.
            memory_context: Relevant memory context to inject.

        Yields:
            Complete sentences from Claude's response.
        """
        if self._client is None:
            raise RuntimeError("Brain not started. Call start() first.")

        # Build the prompt with memory context
        prompt = user_input
        if memory_context:
            prompt = f"[Memory context: {memory_context}]\n\nUser: {user_input}"

        # Send query
        await self._client.query(prompt)

        # Stream response and yield sentences
        text_buffer = ""
        full_response = ""

        async for message in self._client.receive_response():
            if isinstance(message, StreamEvent):
                event = message.event
                if event.get("type") == "content_block_delta":
                    delta = event.get("delta", {})
                    if delta.get("type") == "text_delta":
                        text = delta.get("text", "")
                        text_buffer += text
                        full_response += text

                        # Check for sentence boundaries
                        parts = SENTENCE_END.split(text_buffer)
                        if len(parts) > 1:
                            # Yield all complete sentences
                            for sentence in parts[:-1]:
                                sentence = sentence.strip()
                                if sentence:
                                    yield sentence
                            text_buffer = parts[-1]

            elif isinstance(message, ResultMessage):
                # Final message — yield any remaining text
                if text_buffer.strip():
                    yield text_buffer.strip()
                logger.info(f"Response complete ({len(full_response)} chars)")
                break

    async def think_full(self, user_input: str, memory_context: str = "") -> str:
        """Get the full response as a single string (non-streaming)."""
        sentences = []
        async for sentence in self.think(user_input, memory_context):
            sentences.append(sentence)
        return " ".join(sentences)
