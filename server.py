#!/usr/bin/env python3
"""Mamacita MCP server entrypoint (MVP 1: thread-mesh over stdio)."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from thread_mesh import MemoryStore, register_tools


def create_server(db_path: Path | str | None = None) -> tuple[MCPServer, MemoryStore]:
    mcp = MCPServer("mamacita")
    store = MemoryStore(db_path=db_path)
    register_tools(mcp, store)
    return mcp, store


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "test_memory.db"
        mcp, store = create_server(db_path=db_path)
        try:
            assert mcp.name == "mamacita"

            saved1 = store.save_memory(
                topic="auth",
                title="JWT decision",
                content="Use short-lived access tokens with rotating refresh tokens.",
                tags=["security", "jwt"],
            )
            saved2 = store.save_memory(
                topic="billing",
                title="Stripe webhook",
                content="Verify webhook signatures before processing invoices.",
                tags=["stripe"],
            )
            assert saved1["id"] == 1
            assert saved2["topic"] == "billing"

            topics = store.list_topics()
            assert {t["name"] for t in topics} == {"auth", "billing"}, topics

            ctx = store.get_topic_context("auth", limit=5)
            assert len(ctx["memories"]) == 1
            assert ctx["memories"][0]["tags"] == ["security", "jwt"]

            hits = store.search_memory("rotating")
            assert len(hits) == 1 and hits[0]["topic"] == "auth", hits

            scoped = store.search_memory("webhook", topic="auth")
            assert scoped == [], scoped

            # Verify LIKE fallback path explicitly
            store._fts5 = False
            like_hits = store.search_memory("webhook", topic="billing")
            assert len(like_hits) == 1 and like_hits[0]["title"] == "Stripe webhook"
        finally:
            store.close()
    print("mamacita thread-mesh self-test passed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Mamacita MCP server")
    parser.add_argument("--self-test", action="store_true", help="Run store self-test and exit")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    mcp, store = create_server()
    try:
        mcp.run(transport="stdio")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
