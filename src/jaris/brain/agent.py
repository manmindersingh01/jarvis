"""Claude Agent SDK integration — JARIS's brain with fast/slow paths."""

from __future__ import annotations

import logging
import re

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

# Keywords that suggest we need tool access (web, files, system)
_TOOL_KEYWORDS = re.compile(
    r'\b(open|search|find|look up|check the web|google|browse|weather|'
    r'create file|edit file|delete|run|execute|install|download|'
    r'remember|what do you know|recall|forget)\b',
    re.IGNORECASE,
)


class JarisBrain:
    """Two-path brain:
    - Fast path: simple conversation → Haiku, no tools, effort=low, max_turns=1
    - Tool path: needs search/files/memory → Sonnet, full tools, max_turns=5
    """

    def __init__(self, config: JarisConfig) -> None:
        self.config = config
        self._fast_client: ClaudeSDKClient | None = None
        self._tool_client: ClaudeSDKClient | None = None

    async def start(
        self,
        system_prompt: str,
        mcp_servers: dict[str, McpSdkServerConfig] | None = None,
    ) -> None:
        """Start two persistent CLI instances — one fast, one full."""

        # Fast path: Haiku, no tools, minimal overhead
        fast_options = ClaudeAgentOptions(
            model="claude-haiku-4-5",
            allowed_tools=[],
            disallowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"],
            permission_mode="bypassPermissions",
            max_turns=1,
            max_budget_usd=0.10,
            include_partial_messages=False,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            effort="low",
            thinking={"type": "disabled"},
        )

        # Tool path: Sonnet, full tools + MCP
        tool_options = ClaudeAgentOptions(
            model=self.config.claude.model,
            allowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"],
            permission_mode="bypassPermissions",
            max_turns=self.config.claude.max_turns_per_request,
            max_budget_usd=self.config.claude.max_budget_per_request,
            include_partial_messages=False,
            system_prompt=system_prompt,
            cwd=str(self.config.project_dir),
            mcp_servers=mcp_servers or {},
        )

        self._fast_client = ClaudeSDKClient(options=fast_options)
        await self._fast_client.connect()
        logger.info("Fast brain connected (haiku, no tools)")

        self._tool_client = ClaudeSDKClient(options=tool_options)
        await self._tool_client.connect()
        logger.info(f"Tool brain connected ({self.config.claude.model}, full tools)")

    async def stop(self) -> None:
        if self._fast_client is not None:
            await self._fast_client.disconnect()
            self._fast_client = None
        if self._tool_client is not None:
            await self._tool_client.disconnect()
            self._tool_client = None
        logger.info("Brain disconnected")

    def _needs_tools(self, text: str) -> bool:
        """Does this query need file/web/memory tools?"""
        return bool(_TOOL_KEYWORDS.search(text))

    async def think(self, user_input: str, memory_context: str = "") -> str:
        """Route to fast or tool path based on query."""
        needs_tools = self._needs_tools(user_input)

        if needs_tools:
            logger.info("Using tool brain (sonnet)")
            client = self._tool_client
        else:
            logger.info("Using fast brain (haiku)")
            client = self._fast_client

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
