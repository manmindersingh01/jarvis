"""Claude Agent SDK integration — JARIS's brain."""

from __future__ import annotations

import logging

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TextBlock,
)
from claude_agent_sdk.types import McpSdkServerConfig

from jaris.config import JarisConfig

logger = logging.getLogger(__name__)


class JarisBrain:
    """Wraps Claude Agent SDK to provide JARIS's reasoning capabilities."""

    def __init__(self, config: JarisConfig) -> None:
        self.config = config
        self._client: ClaudeSDKClient | None = None

    async def start(
        self,
        system_prompt: str,
        mcp_servers: dict[str, McpSdkServerConfig] | None = None,
    ) -> None:
        """Initialize the Claude Agent SDK client."""
        options = ClaudeAgentOptions(
            model=self.config.claude.model,
            allowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"],
            permission_mode="bypassPermissions",
            max_turns=self.config.claude.max_turns_per_request,
            max_budget_usd=self.config.claude.max_budget_per_request,
            include_partial_messages=False,  # We only need the final result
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

    async def think(self, user_input: str, memory_context: str = "") -> str:
        """Send user input to Claude and return the full response text.

        Args:
            user_input: Transcribed user speech.
            memory_context: Relevant memory context to inject.

        Returns:
            Complete response text from Claude.
        """
        if self._client is None:
            raise RuntimeError("Brain not started. Call start() first.")

        prompt = user_input
        if memory_context:
            prompt = f"[Memory context: {memory_context}]\n\nUser: {user_input}"

        await self._client.query(prompt)

        # Collect the final response text.
        # With include_partial_messages=False, the SDK sends complete
        # AssistantMessage objects (not StreamEvent deltas).  The final
        # ResultMessage.result also carries the text.  We prefer
        # ResultMessage.result when available because it is authoritative;
        # otherwise we fall back to the last AssistantMessage's TextBlocks.
        full_text = ""

        async for message in self._client.receive_response():
            if isinstance(message, AssistantMessage):
                # Keep only the latest assistant turn's text blocks.
                # Earlier assistant messages in multi-turn tool-use
                # sequences are intermediate; the last one is the reply.
                parts = [
                    block.text
                    for block in message.content
                    if isinstance(block, TextBlock)
                ]
                if parts:
                    full_text = "".join(parts)
            elif isinstance(message, ResultMessage):
                if message.result:
                    full_text = message.result
                logger.info(f"Response complete ({len(full_text)} chars)")
                break

        return full_text.strip()
