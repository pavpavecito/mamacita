"""Tests for token counting and CLAUDE.md linting."""

from pathlib import Path

import pytest

from mamacita import tokens
from mamacita.linter import lint_file, lint_text, parse_sections


def test_count_tokens_empty_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    assert tokens.count_tokens("") == 0
    monkeypatch.setattr(tokens, "_get_encoding", lambda _name: None)
    assert tokens.count_tokens("abcd" * 10) == 10


def test_parse_sections_ignores_headings_inside_fences() -> None:
    md = (
        "# Title\n\n"
        "Intro line.\n\n"
        "## Code Example\n"
        "```python\n"
        "# not a markdown heading\n"
        "print('hi')\n"
        "```\n"
    )
    sections = parse_sections(md)
    headings = [h for h, _lvl, _body, _line in sections]
    assert headings == ["Title", "Code Example"]


def test_lint_text_ok_and_rich_format() -> None:
    md = "# Project\n\n## Rules\n- Keep functions small and focused.\n"
    report = lint_text(md, max_tokens=500)
    assert report.status == "ok"
    assert report.issues == []
    rendered = report.format_rich()
    assert "CLAUDE.md Lint" in rendered
    assert "OK" in rendered


def test_lint_text_flags_budget_section_duplicates_and_code_blocks() -> None:
    dup = "Always run pytest before committing any changes to the repository."
    big_code = "\n".join(f"x_{i} = {i}" for i in range(35))
    long_section = " ".join(["instruction"] * 500)
    md = (
        "# Repo\n\n"
        "## Heavy Section\n"
        f"{long_section}\n\n"
        "## Duplicates\n"
        f"- {dup}\n"
        f"- {dup}\n\n"
        "## Big Block\n"
        "```python\n"
        f"{big_code}\n"
        "```\n"
    )
    report = lint_text(md, max_tokens=200, section_max_tokens=100, max_code_block_lines=30)
    assert report.status == "error"
    messages = "\n".join(i.message for i in report.issues)
    assert "exceed budget" in messages
    assert "Heavy Section" in messages
    assert "Duplicate line (2x)" in messages
    assert "Large code block" in messages


def test_lint_file_reads_and_errors(tmp_path: Path) -> None:
    missing = tmp_path / "MISSING.md"
    with pytest.raises(FileNotFoundError):
        lint_file(missing)

    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text("# App\n\n## Setup\nRun pytest.\n", encoding="utf-8")
    report = lint_file(claude_md, max_tokens=1000)
    assert report.status == "ok"
    assert report.total_tokens > 0
