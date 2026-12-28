"""MCP tool registrations for thread-mesh."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .store import MemoryStore


def register_tools(mcp: MCPServer, store: MemoryStore) -> None:
    """Register thread-mesh memory tools on the given MCPServer."""

    @mcp.tool()
    def save_memory(
        topic: str,
        title: str,
        content: str,
        tags: list[str] = [],
    ) -> dict[str, Any]:
        """Save a memory entry under a topic, creating the topic if needed."""
        return store.save_memory(topic=topic, title=title, content=content, tags=tags)

    @mcp.tool()
    def get_topic_context(topic: str, limit: int = 5) -> dict[str, Any]:
        """Retrieve recent memories and metadata for a topic."""
        return store.get_topic_context(topic=topic, limit=limit)

    @mcp.tool()
    def list_topics() -> list[dict[str, Any]]:
        """List all saved topics with descriptions and memory counts."""
        return store.list_topics()

    @mcp.tool()
    def search_memory(query: str, topic: str | None = None) -> list[dict[str, Any]]:
        """Search saved memories by query, optionally filtered by topic."""
        return store.search_memory(query=query, topic=topic)
