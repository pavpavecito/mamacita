---
name: split
description: Split oversized CLAUDE.md sections into modular .claude/skills/<slug>/SKILL.md files to save tokens.
---

# /mamacita:split

Run the `split_claude_md` MCP tool to slim down `CLAUDE.md` by extracting heavy sections into `.claude/skills/<slug>/SKILL.md`.

1. First preview with `split_claude_md(path="CLAUDE.md", dry_run=True)` and show the user which sections will be extracted and how many tokens will be saved.
2. Once confirmed, run `split_claude_md(path="CLAUDE.md", dry_run=False)` to write the skill files and update `CLAUDE.md`.
