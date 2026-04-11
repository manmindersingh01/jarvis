"""ChromaDB vector store for semantic memory search."""

from __future__ import annotations

import logging
from pathlib import Path

import chromadb

logger = logging.getLogger(__name__)


class VectorStore:
    """ChromaDB-based vector store for conversation and knowledge embeddings."""

    def __init__(self, persist_dir: str | Path) -> None:
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client: chromadb.ClientAPI | None = None
        self._conversations: chromadb.Collection | None = None
        self._knowledge: chromadb.Collection | None = None

    def load(self) -> None:
        """Initialize ChromaDB with persistent storage."""
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))

        self._conversations = self._client.get_or_create_collection(
            name="conversations",
            metadata={"hnsw:space": "cosine"},
        )
        self._knowledge = self._client.get_or_create_collection(
            name="knowledge",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(f"Vector store loaded: {self.persist_dir}")
        logger.info(
            f"  Conversations: {self._conversations.count()} entries, "
            f"Knowledge: {self._knowledge.count()} entries"
        )

    def add_conversation(self, turn_id: str, text: str, metadata: dict | None = None) -> None:
        """Store a conversation turn with its embedding."""
        if self._conversations is None:
            return
        meta = metadata or {}
        self._conversations.add(
            ids=[turn_id],
            documents=[text],
            metadatas=[meta],
        )

    def search_conversations(self, query: str, n_results: int = 5) -> list[dict]:
        """Search conversations by semantic similarity."""
        if self._conversations is None or self._conversations.count() == 0:
            return []
        results = self._conversations.query(
            query_texts=[query],
            n_results=min(n_results, self._conversations.count()),
        )
        return [
            {
                "id": results["ids"][0][i],
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else 0,
            }
            for i in range(len(results["ids"][0]))
        ]

    def add_knowledge(self, fact_id: str, text: str, metadata: dict | None = None) -> None:
        """Store a knowledge fact with its embedding."""
        if self._knowledge is None:
            return
        meta = metadata or {}
        self._knowledge.upsert(
            ids=[fact_id],
            documents=[text],
            metadatas=[meta],
        )

    def search_knowledge(self, query: str, n_results: int = 5) -> list[dict]:
        """Search knowledge base by semantic similarity."""
        if self._knowledge is None or self._knowledge.count() == 0:
            return []
        results = self._knowledge.query(
            query_texts=[query],
            n_results=min(n_results, self._knowledge.count()),
        )
        return [
            {
                "id": results["ids"][0][i],
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else 0,
            }
            for i in range(len(results["ids"][0]))
        ]
