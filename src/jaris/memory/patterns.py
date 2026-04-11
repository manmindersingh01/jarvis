"""Usage pattern tracking for learning user habits."""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime

logger = logging.getLogger(__name__)


class PatternTracker:
    """Tracks usage patterns to learn user habits over time.

    Phase 1: Basic tracking only. Proactive features in Phase 2+.
    """

    def __init__(self) -> None:
        self._interaction_times: list[datetime] = []
        self._topic_counts: Counter = Counter()
        self._response_style_feedback: list[str] = []

    def record_interaction(self, topic: str = "") -> None:
        """Record that an interaction happened."""
        self._interaction_times.append(datetime.now())
        if topic:
            self._topic_counts[topic] += 1

    def get_common_topics(self, n: int = 5) -> list[tuple[str, int]]:
        """Get the most common interaction topics."""
        return self._topic_counts.most_common(n)

    def get_interaction_count(self) -> int:
        """Total number of interactions this session."""
        return len(self._interaction_times)
