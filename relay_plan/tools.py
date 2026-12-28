"""MCP tool registrations for relay-plan."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from thread_mesh import MemoryStore

from .client import RelayClient
from .router import build_plan, get_model_config, list_models_info


def register_relay_tools(
    mcp: MCPServer,
    store: MemoryStore,
    client: RelayClient | None = None,
) -> None:
    """Register relay-plan tools on the given MCPServer."""
    relay_client = client or RelayClient()

    @mcp.tool()
    def plan_task(goal: str, constraints: str = "") -> dict[str, Any]:
        """Break a goal into ordered, role-assigned subtasks."""
        return build_plan(goal=goal, constraints=constraints)

    @mcp.tool()
    def delegate_subtask(
        prompt: str,
        role: str = "coder",
        model_override: str | None = None,
        topic: str | None = None,
    ) -> dict[str, Any]:
        """Delegate a subtask to a role-mapped model and optionally save a summary to thread-mesh."""
        cfg = get_model_config(role=role, model_override=model_override)
        result = relay_client.chat(
            base_url=cfg["base_url"],
            model=cfg["model"],
            fallback_model=cfg["fallback_model"],
            prompt=prompt,
        )
        saved_memory = None
        if topic:
            summary = result["content"].strip()
            if len(summary) > 500:
                summary = summary[:497] + "..."
            saved_memory = store.save_memory(
                topic=topic,
                title=f"[{role}] {prompt[:60]}",
                content=summary,
                tags=["relay-plan", role],
            )
        return {
            "role": role,
            "model": result["model"],
            "used_fallback": result["used_fallback"],
            "content": result["content"],
            "saved_memory_id": saved_memory["id"] if saved_memory else None,
        }

    @mcp.tool()
    def list_models() -> dict[str, Any]:
        """List configured roles, models, base URL, and whether the API key is set."""
        return list_models_info()
