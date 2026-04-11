"""Conversation history management with semantic search."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from jaris.memory.store import VectorStore

logger = logging.getLogger(__name__)


class ConversationMemory:
    """Manages conversation history with vector search for relevant recall."""

    def __init__(self, vector_store: VectorStore) -> None:
        self._store = vector_store
        self._session_turns: list[dict] = []

    def add_turn(self, role: str, text: str) -> None:
        """Record a conversation turn.

        Args:
            role: 'user' or 'assistant'
            text: The spoken/responded text
        """
        turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now().isoformat()

        turn = {
            "id": turn_id,
            "role": role,
            "text": text,
            "timestamp": timestamp,
        }
        self._session_turns.append(turn)

        # Store in vector DB for semantic search
        self._store.add_conversation(
            turn_id=turn_id,
            text=f"[{role}] {text}",
            metadata={"role": role, "timestamp": timestamp},
        )

    def get_recent_turns(self, n: int = 10) -> list[dict]:
        """Get the most recent N turns from this session."""
        return self._session_turns[-n:]

    def search_relevant(self, query: str, n_results: int = 5) -> list[dict]:
        """Search for conversation turns relevant to the query."""
        return self._store.search_conversations(query, n_results=n_results)

    def build_context(self, current_query: str, max_tokens: int = 2000) -> str:
        """Build a memory context string for the current query.

        Combines recent conversation turns with semantically relevant past turns.
        Stays within the approximate token budget.
        """
        parts = []
        char_budget = max_tokens * 4  # Rough chars-to-tokens ratio

        # Add recent turns (last 5)
        recent = self.get_recent_turns(5)
        if recent:
            parts.append("Recent conversation:")
            for turn in recent:
                line = f"  {turn['role']}: {turn['text']}"
                parts.append(line)

        # Add relevant past turns (semantic search)
        relevant = self.search_relevant(current_query, n_results=3)
        if relevant:
            # Filter out turns that are already in recent
            recent_ids = {t["id"] for t in recent}
            novel = [r for r in relevant if r["id"] not in recent_ids]
            if novel:
                parts.append("\nRelevant past conversations:")
                for r in novel:
                    parts.append(f"  {r['text']}")

        context = "\n".join(parts)

        # Truncate to budget
        if len(context) > char_budget:
            context = context[:char_budget] + "..."

        return context
