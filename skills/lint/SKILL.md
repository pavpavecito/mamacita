---
name: lint
description: Lint CLAUDE.md for token bloat, oversized sections, duplicate lines, and large code blocks.
---

# /mamacita:lint

Run the `lint_claude_md` MCP tool on the repository's `CLAUDE.md` (default `max_tokens: 1500`).

1. Call `lint_claude_md(path="CLAUDE.md", max_tokens=1500)`.
2. Present the total token count, line count, status (`ok`, `warn`, or `error`), and any flagged issues or oversized sections.
3. If `CLAUDE.md` exceeds the budget, recommend running `/mamacita:split` to extract heavy sections into `.claude/skills/`.
