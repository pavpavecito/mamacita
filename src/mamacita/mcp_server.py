"""Stdio MCP server exposing mamacita's linter, splitter, and model router."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from mamacita.linter import lint_file
from mamacita.router import plan_and_route
from mamacita.splitter import split_file
from mamacita.tokens import count_tokens

mcp = MCPServer(
    name="mamacita",
    instructions=(
        "Pre-flight token optimizer (CLAUDE.md linter & skill splitter) "
        "and plan-first multi-model router."
    ),
)


@mcp.tool()
def lint_claude_md(path: str = "CLAUDE.md", max_tokens: int = 1500) -> dict[str, Any]:
    """Lint a CLAUDE.md file for token budget, oversized sections, duplicates, and code blocks."""
    report = lint_file(path=path, max_tokens=max_tokens)
    return report.to_dict()


@mcp.tool()
def split_claude_md(
    path: str = "CLAUDE.md",
    output_dir: str = ".claude/skills",
    min_tokens: int = 150,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Split heavy CLAUDE.md sections into modular .claude/skills/<slug>/SKILL.md files."""
    result = split_file(
        path=path,
        output_dir=output_dir,
        min_tokens=min_tokens,
        dry_run=dry_run,
    )
    return result.to_dict()


@mcp.tool()
def plan_task(
    task: str,
    repo_root: str = ".",
    config_path: str | None = None,
    execute: bool = False,
) -> dict[str, Any]:
    """Scan the repo tree, generate a JSON plan, and route each step to its configured model."""
    return plan_and_route(
        task=task,
        repo_root=repo_root,
        config_path=config_path,
        execute=execute,
    )


@mcp.tool()
def count_text_tokens(text: str) -> dict[str, int]:
    """Count tokens in a text string using tiktoken (with len(text) // 4 fallback)."""
    return {"tokens": count_tokens(text), "chars": len(text)}


def main() -> None:
    """Run the mamacita MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
