"""MCP tools that let Claude read/write JARIS's memory during conversations."""

from __future__ import annotations

import logging
from typing import Any

from claude_agent_sdk import SdkMcpTool, create_sdk_mcp_server, tool
from claude_agent_sdk.types import McpSdkServerConfig

from jaris.memory.knowledge import KnowledgeBase
from jaris.memory.store import VectorStore

logger = logging.getLogger(__name__)

# Module-level references set by create_memory_server()
_knowledge: KnowledgeBase | None = None
_vector_store: VectorStore | None = None


@tool(
    "remember_fact",
    "Save a fact about the user to long-term memory. Use this when the user tells you something worth remembering — preferences, personal info, important dates, goals, etc. Examples: 'My birthday is March 5th', 'I prefer dark mode', 'My dentist is Dr. Smith'.",
    {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "description": "Category: personal, preference, work, health, finance, social, or general",
            },
            "key": {
                "type": "string",
                "description": "Short label for the fact, e.g. 'birthday', 'favorite_color', 'dentist_name'",
            },
            "value": {
                "type": "string",
                "description": "The fact itself, e.g. 'March 5th', 'dark blue', 'Dr. Smith on Oak Street'",
            },
        },
        "required": ["category", "key", "value"],
    },
)
async def remember_fact(args: dict[str, Any]) -> dict[str, Any]:
    if _knowledge is None:
        return {"content": [{"type": "text", "text": "Memory system not available."}]}

    _knowledge.save_fact(
        category=args["category"],
        key=args["key"],
        value=args["value"],
        source="conversation",
    )
    logger.info(f"Memory saved: [{args['category']}] {args['key']} = {args['value']}")
    return {
        "content": [
            {"type": "text", "text": f"Remembered: {args['key']} = {args['value']}"}
        ]
    }


@tool(
    "remember_contact",
    "Save information about a person the user mentions. Use when the user tells you about someone important in their life.",
    {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Person's name"},
            "relationship": {
                "type": "string",
                "description": "Relationship to user, e.g. 'friend', 'coworker', 'manager', 'sibling'",
            },
            "details": {
                "type": "string",
                "description": "Any relevant details about this person",
            },
        },
        "required": ["name"],
    },
)
async def remember_contact(args: dict[str, Any]) -> dict[str, Any]:
    if _knowledge is None:
        return {"content": [{"type": "text", "text": "Memory system not available."}]}

    _knowledge.save_contact(
        name=args["name"],
        relationship=args.get("relationship", ""),
        details=args.get("details", ""),
    )
    logger.info(f"Contact saved: {args['name']}")
    return {
        "content": [
            {"type": "text", "text": f"Remembered contact: {args['name']}"}
        ]
    }


@tool(
    "recall_memories",
    "Search your memory for facts and past conversations related to a topic. Use this when you need to remember something the user told you before, or to check what you know about a topic.",
    {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "What to search for in memory",
            },
        },
        "required": ["query"],
    },
)
async def recall_memories(args: dict[str, Any]) -> dict[str, Any]:
    results = []
    query = args["query"]

    # Search knowledge base
    if _knowledge is not None:
        facts = _knowledge.search_facts(query)
        if facts:
            results.append("Known facts:")
            for f in facts[:10]:
                results.append(f"  [{f['category']}] {f['key']}: {f['value']}")

    # Search conversation history
    if _vector_store is not None:
        convos = _vector_store.search_conversations(query, n_results=5)
        if convos:
            results.append("\nRelevant past conversations:")
            for c in convos:
                results.append(f"  {c['text']}")

    if not results:
        return {"content": [{"type": "text", "text": "No memories found for this topic."}]}

    return {"content": [{"type": "text", "text": "\n".join(results)}]}


@tool(
    "list_all_facts",
    "List everything you know about the user from long-term memory. Use when the user asks 'what do you know about me?' or similar.",
    {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "description": "Optional: filter by category (personal, preference, work, etc.). Omit to list all.",
            },
        },
    },
)
async def list_all_facts(args: dict[str, Any]) -> dict[str, Any]:
    if _knowledge is None:
        return {"content": [{"type": "text", "text": "Memory system not available."}]}

    category = args.get("category")
    facts = _knowledge.get_facts(category=category)

    if not facts:
        return {"content": [{"type": "text", "text": "No facts stored yet."}]}

    lines = []
    for f in facts:
        lines.append(f"[{f['category']}] {f['key']}: {f['value']}")

    prefs = _knowledge.get_all_preferences()
    if prefs:
        lines.append("\nPreferences:")
        for p in prefs:
            lines.append(f"  {p['domain']}: {p['preference']}")

    return {"content": [{"type": "text", "text": "\n".join(lines)}]}


def create_memory_server(
    knowledge: KnowledgeBase, vector_store: VectorStore
) -> McpSdkServerConfig:
    """Create an MCP server with memory tools for Claude to use."""
    global _knowledge, _vector_store
    _knowledge = knowledge
    _vector_store = vector_store

    server = create_sdk_mcp_server(
        name="jaris-memory",
        version="1.0.0",
        tools=[remember_fact, remember_contact, recall_memories, list_all_facts],
    )
    logger.info("Memory MCP server created with 4 tools")
    return server
