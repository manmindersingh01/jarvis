"""Claude Agent SDK integration — JARIS's brain with three-tier routing."""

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

# Sonnet = deep research, multi-step web search, complex analysis
_SONNET_PHRASES = [
    "research", "deep dive", "find me the best", "compare options",
    "look into", "investigate", "thorough search",
    "search and summarize", "find alternatives",
]

# Opus = creating/building/writing something substantial
_OPUS_PHRASES = [
    "write a", "write me", "write code", "code a", "code for",
    "build a", "build me", "create a", "create me",
    "design a", "design me", "plan a", "plan me", "plan my week",
    "make a plan", "make me a",
    "analyze my", "analyze this", "analyze the",
    "debug this", "debug my", "fix this", "fix my", "fix the bug",
    "implement", "refactor", "optimize",
    "compare these", "compare the",
    "walk me through", "step by step", "in detail",
    "write a script", "review my", "review this",
    "explain in detail", "explain how to",
    "architecture for",
]


class JarisBrain:
    """Three-tier brain:
    - Tier 1 (Haiku):  everything normal — chat, music, apps, weather, quick tasks
    - Tier 2 (Sonnet): deep research, multi-step web searches, thorough investigation
    - Tier 3 (Opus):   creating code, building things, complex analysis, review
    """

    def __init__(self, config: JarisConfig) -> None:
        self.config = config
        self._haiku_client: ClaudeSDKClient | None = None
        self._sonnet_client: ClaudeSDKClient | None = None
        self._opus_client: ClaudeSDKClient | None = None

    async def start(
        self,
        system_prompt: str,
        mcp_servers: dict[str, McpSdkServerConfig] | None = None,
    ) -> None:
        """Start three persistent CLI instances — haiku, sonnet, opus."""

        mcp = mcp_servers or {}
        allowed_tools = ["Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"]

        # Tier 1: Haiku — fast, handles everything normal (chat, music, apps, weather)
        haiku_options = ClaudeAgentOptions(
            model="claude-haiku-4-5",
            allowed_tools=allowed_tools,
            permission_mode="bypassPermissions",
            max_turns=2,
            max_budget_usd=0.15,
            include_partial_messages=False,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            mcp_servers=mcp,
            effort="low",
        )

        # Tier 2: Sonnet — moderate tasks, full tools + MCP
        sonnet_options = ClaudeAgentOptions(
            model="claude-sonnet-4-6",
            allowed_tools=allowed_tools,
            permission_mode="bypassPermissions",
            max_turns=3,
            max_budget_usd=self.config.claude.max_budget_per_request,
            include_partial_messages=False,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            mcp_servers=mcp,
        )

        # Tier 3: Opus — complex tasks, full tools + MCP
        opus_options = ClaudeAgentOptions(
            model="claude-opus-4-6",
            allowed_tools=allowed_tools,
            permission_mode="bypassPermissions",
            max_turns=5,
            max_budget_usd=self.config.claude.max_budget_per_request,
            include_partial_messages=False,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            mcp_servers=mcp,
        )

        self._haiku_client = ClaudeSDKClient(options=haiku_options)
        await self._haiku_client.connect()
        logger.info("Tier 1 brain connected (haiku, no tools)")

        self._sonnet_client = ClaudeSDKClient(options=sonnet_options)
        await self._sonnet_client.connect()
        logger.info("Tier 2 brain connected (sonnet, full tools)")

        self._opus_client = ClaudeSDKClient(options=opus_options)
        await self._opus_client.connect()
        logger.info("Tier 3 brain connected (opus, full tools)")

    async def stop(self) -> None:
        for name, attr in [("haiku", "_haiku_client"), ("sonnet", "_sonnet_client"), ("opus", "_opus_client")]:
            client = getattr(self, attr)
            if client is not None:
                await client.disconnect()
                setattr(self, attr, None)
        logger.info("Brain disconnected")

    def _classify_complexity(self, text: str) -> str:
        """Classify query → 'haiku', 'sonnet', or 'opus'.

        Haiku handles EVERYTHING normal: chat, music, apps, weather, quick tasks.
        Sonnet only for deep research / multi-step investigation.
        Opus only for creating code, building things, complex analysis.
        """
        text_lower = text.lower()

        # Opus: creating/building/writing something substantial
        if any(phrase in text_lower for phrase in _OPUS_PHRASES):
            return "opus"

        # Sonnet: deep research, thorough investigation
        if any(phrase in text_lower for phrase in _SONNET_PHRASES):
            return "sonnet"

        # Haiku: everything else (chat, music, apps, weather, simple tasks)
        return "haiku"

    async def think(self, user_input: str, memory_context: str = "") -> str:
        """Route to haiku, sonnet, or opus based on query complexity."""
        tier = self._classify_complexity(user_input)

        if tier == "opus":
            logger.info("Using opus (complex task)")
            client = self._opus_client
        elif tier == "sonnet":
            logger.info("Using sonnet (deep research)")
            client = self._sonnet_client
        else:
            logger.info("Using haiku (fast)")
            client = self._haiku_client

        if client is None:
            raise RuntimeError("Brain not started.")

        prompt = user_input
        if memory_context:
            prompt = f"[Memory context: {memory_context}]\n\nUser: {user_input}"

        await client.query(prompt)

        full_text = ""
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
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
