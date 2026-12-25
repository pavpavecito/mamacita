# mamacita

Pre-flight token optimizer (`CLAUDE.md` linter & skill splitter) and plan-first multi-model router for **Claude Code** and **Google Antigravity CLI**.

## Features

1. **Token Linter (`lint`)**: Checks `CLAUDE.md` token/line budgets, flags oversized sections, duplicate lines, and large code blocks.
2. **Skill Splitter (`split`)**: Extracts heavy `CLAUDE.md` sections into modular `.claude/skills/<slug>/SKILL.md` files and leaves a slim index in `CLAUDE.md`.
3. **Plan-First Model Router (`plan`)**: Scans the repository tree, generates a structured JSON plan, and routes each step to the right OpenAI-compatible model (`architect`, `coder`, `reviewer`, `fast`).

## Installation

```bash
pip install -e .
```

## Setup

- **Claude Code**: Load this directory as a plugin; `.mcp.json` and `hooks/hooks.json` are auto-discovered.
- **Antigravity CLI**: Merge `antigravity-mcp.json` into `~/.gemini/config/mcp_config.json`.
- **Model Routing**: Copy `config.example.yaml` to `config.yaml` (or set `MAMACITA_CONFIG`).

## Slash Commands & MCP Tools

| Slash Command | MCP Tool | Purpose |
| --- | --- | --- |
| `/mamacita:lint` | `lint_claude_md` | Audit `CLAUDE.md` token usage |
| `/mamacita:split` | `split_claude_md` | Extract heavy sections into `.claude/skills/` |
| `/mamacita:plan` | `plan_task` | Build & route a step-by-step coding plan |
| — | `count_text_tokens` | Count tokens using `tiktoken` (or `len // 4` fallback) |

## Tests

```bash
pytest
```
