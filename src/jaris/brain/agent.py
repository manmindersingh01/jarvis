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

# Complex = user wants you to CREATE/BUILD/WRITE something (action phrases, not questions)
_COMPLEX_PHRASES = [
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

# Moderate = needs tools (web search, files, Spotify, system commands)
_MODERATE_KEYWORDS = [
    "search", "find", "look up", "check the web", "google", "browse",
    "open", "run", "execute", "remember", "what do you know",
    "recall", "forget", "weather", "news", "email", "file",
    "download", "install", "show me",
    # Spotify / music control
    "play", "pause", "skip", "next song", "previous", "spotify",
    "music", "song", "track", "playlist", "volume", "queue",
    "what's playing", "now playing", "resume", "shuffle", "repeat",
]


class JarisBrain:
    """Three-tier brain:
    - Tier 1 (Haiku):  simple conversation — no tools, effort=low, max_turns=1
    - Tier 2 (Sonnet): moderate tasks — full tools + MCP, max_turns=3
    - Tier 3 (Opus):   complex tasks — full tools + MCP, max_turns=5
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

        # Tier 1: Haiku — simple chat, no tools, fast
        haiku_options = ClaudeAgentOptions(
            model="claude-haiku-4-5",
            allowed_tools=[],
            disallowed_tools=allowed_tools,
            permission_mode="bypassPermissions",
            max_turns=1,
            max_budget_usd=0.10,
            include_partial_messages=False,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            effort="low",
            thinking={"type": "disabled"},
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
        """Classify query complexity → 'simple', 'moderate', or 'complex'.

        Uses phrases (not single words) for complex to avoid false positives.
        'What are my plans?' → simple (asking, not creating)
        'Plan my week for me' → complex (creating something)
        'Play some music' → moderate (needs Spotify tools)
        """
        text_lower = text.lower()

        # Complex: requires creating/building/writing — match PHRASES not words
        if any(phrase in text_lower for phrase in _COMPLEX_PHRASES):
            return "complex"

        # Moderate: needs tools (web, files, Spotify, system)
        if any(kw in text_lower for kw in _MODERATE_KEYWORDS):
            return "moderate"

        # Simple: everything else (greetings, questions, casual chat)
        return "simple"

    async def think(self, user_input: str, memory_context: str = "") -> str:
        """Route to haiku, sonnet, or opus based on query complexity."""
        tier = self._classify_complexity(user_input)

        if tier == "complex":
            logger.info("Using Tier 3 brain (opus)")
            client = self._opus_client
        elif tier == "moderate":
            logger.info("Using Tier 2 brain (sonnet)")
            client = self._sonnet_client
        else:
            logger.info("Using Tier 1 brain (haiku)")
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
