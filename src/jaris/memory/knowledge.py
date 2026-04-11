"""SQLite personal knowledge base for structured facts."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class KnowledgeBase:
    """SQLite-based personal knowledge base for structured facts about the user."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    def load(self) -> None:
        """Initialize the database and create tables."""
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._create_tables()
        logger.info(f"Knowledge base loaded: {self.db_path}")

    def _create_tables(self) -> None:
        assert self._conn is not None
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                source TEXT DEFAULT 'user',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(category, key)
            );

            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                relationship TEXT,
                details TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL,
                preference TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(domain, preference)
            );
        """)
        self._conn.commit()

    def save_fact(self, category: str, key: str, value: str, source: str = "user") -> None:
        """Save or update a fact."""
        assert self._conn is not None
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT INTO facts (category, key, value, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(category, key) DO UPDATE SET
                   value = excluded.value,
                   source = excluded.source,
                   updated_at = excluded.updated_at""",
            (category, key, value, source, now, now),
        )
        self._conn.commit()
        logger.info(f"Fact saved: [{category}] {key} = {value}")

    def get_facts(self, category: str | None = None) -> list[dict]:
        """Get all facts, optionally filtered by category."""
        assert self._conn is not None
        if category:
            rows = self._conn.execute(
                "SELECT * FROM facts WHERE category = ? ORDER BY updated_at DESC",
                (category,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM facts ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def search_facts(self, query: str) -> list[dict]:
        """Search facts by key or value containing the query."""
        assert self._conn is not None
        rows = self._conn.execute(
            "SELECT * FROM facts WHERE key LIKE ? OR value LIKE ? ORDER BY updated_at DESC",
            (f"%{query}%", f"%{query}%"),
        ).fetchall()
        return [dict(row) for row in rows]

    def save_contact(self, name: str, relationship: str = "", details: str = "") -> None:
        """Save or update a contact."""
        assert self._conn is not None
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT INTO contacts (name, relationship, details, created_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                   relationship = excluded.relationship,
                   details = excluded.details""",
            (name, relationship, details, now),
        )
        self._conn.commit()

    def save_preference(self, domain: str, preference: str) -> None:
        """Save a user preference."""
        assert self._conn is not None
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT OR IGNORE INTO preferences (domain, preference, created_at)
               VALUES (?, ?, ?)""",
            (domain, preference, now),
        )
        self._conn.commit()

    def get_all_preferences(self) -> list[dict]:
        """Get all preferences."""
        assert self._conn is not None
        rows = self._conn.execute(
            "SELECT * FROM preferences ORDER BY domain"
        ).fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
