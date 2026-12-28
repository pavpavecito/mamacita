#!/usr/bin/env python3
"""Mamacita MCP server entrypoint (thread-mesh + relay-plan over stdio)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from mcp.server.mcpserver import MCPServer

from relay_plan import RelayClient, build_plan, list_models_info, register_relay_tools
from thread_mesh import MemoryStore, register_tools


def create_server(
    db_path: Path | str | None = None,
    relay_client: RelayClient | None = None,
) -> tuple[MCPServer, MemoryStore]:
    mcp = MCPServer("mamacita")
    store = MemoryStore(db_path=db_path)
    register_tools(mcp, store)
    register_relay_tools(mcp, store, client=relay_client)
    return mcp, store


def run_self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "test_memory.db"
        mcp, store = create_server(db_path=db_path)
        try:
            assert mcp.name == "mamacita"

            # Verify all 7 MCP tools are registered
            tool_names = {t.name for t in asyncio.run(mcp.list_tools())}
            expected = {
                "save_memory",
                "get_topic_context",
                "list_topics",
                "search_memory",
                "plan_task",
                "delegate_subtask",
                "list_models",
            }
            assert tool_names == expected, tool_names

            # thread-mesh checks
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

            store._fts5 = False
            like_hits = store.search_memory("webhook", topic="billing")
            assert len(like_hits) == 1 and like_hits[0]["title"] == "Stripe webhook"

            # relay-plan checks
            plan = build_plan("Add rate limiting and docs", "Use stdlib only")
            assert len(plan["subtasks"]) == 4
            assert [s["role"] for s in plan["subtasks"]] == [
                "architect",
                "coder",
                "reviewer",
                "fast",
            ]

            models_info = list_models_info()
            assert set(models_info["roles"]) == {"architect", "coder", "reviewer", "fast"}
            assert isinstance(models_info["api_key_set"], bool)
            assert "NVIDIA_API_KEY" not in json.dumps(models_info) or "api_key_env" in models_info

            # Mocked delegate_subtask (with fallback retry & thread-mesh save)
            class _FakeResp:
                def __init__(self, body: dict) -> None:
                    self._body = json.dumps(body).encode("utf-8")

                def read(self) -> bytes:
                    return self._body

                def __enter__(self) -> _FakeResp:
                    return self

                def __exit__(self, *_: object) -> None:
                    return None

            with patch.dict(os.environ, {"NVIDIA_API_KEY": "test-key-not-real"}), patch(
                "urllib.request.urlopen",
                side_effect=[
                    TimeoutError("simulated timeout"),
                    _FakeResp(
                        {
                            "model": "meta/llama-3.3-70b-instruct",
                            "choices": [{"message": {"content": "Implemented token bucket limiter."}}],
                        }
                    ),
                ],
            ):
                res = asyncio.run(
                    mcp.call_tool(
                        "delegate_subtask",
                        {
                            "prompt": "Implement token bucket",
                            "role": "coder",
                            "topic": "ratelimit",
                        },
                    )
                )
                assert res is not None

            rl_ctx = store.get_topic_context("ratelimit")
            assert len(rl_ctx["memories"]) == 1
            assert "Implemented token bucket limiter." in rl_ctx["memories"][0]["content"]
        finally:
            store.close()
    print("mamacita thread-mesh + relay-plan self-test passed")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Mamacita MCP server")
    parser.add_argument("--self-test", action="store_true", help="Run self-test and exit")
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
