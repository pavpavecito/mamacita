"""CLAUDE.md linter for token budgets, oversized sections, duplicates, and code blocks."""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from mamacita.tokens import count_tokens

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^\s*```")


@dataclass(slots=True)
class LintIssue:
    """A single lint finding."""

    severity: str
    message: str
    section: str | None = None


@dataclass(slots=True)
class SectionInfo:
    """Token and line metrics for a markdown section."""

    heading: str
    level: int
    tokens: int
    lines: int
    start_line: int


@dataclass(slots=True)
class LintReport:
    """Structured lint result for a CLAUDE.md file."""

    path: str
    total_tokens: int
    total_lines: int
    max_tokens: int
    status: str
    sections: list[SectionInfo]
    issues: list[LintIssue]

    def to_dict(self) -> dict[str, Any]:
        """Convert report to a JSON-serializable dictionary."""
        return asdict(self)

    def format_rich(self) -> str:
        """Render a human-readable summary table using Rich."""
        buf = io.StringIO()
        console = Console(file=buf, force_terminal=False, width=100)
        console.print(
            f"[bold]CLAUDE.md Lint[/bold] ({self.path}) — "
            f"status: [bold]{self.status.upper()}[/bold], "
            f"tokens: {self.total_tokens}/{self.max_tokens}, lines: {self.total_lines}"
        )
        if self.sections:
            table = Table(show_header=True, header_style="bold")
            table.add_column("Section")
            table.add_column("Level", justify="right")
            table.add_column("Tokens", justify="right")
            table.add_column("Lines", justify="right")
            for sec in self.sections:
                table.add_row(sec.heading, str(sec.level), str(sec.tokens), str(sec.lines))
            console.print(table)
        for issue in self.issues:
            console.print(f"[{issue.severity.upper()}] {issue.message}")
        return buf.getvalue().strip()


def parse_sections(text: str) -> list[tuple[str, int, str, int]]:
    """Split markdown text into (heading, level, raw_text, start_line) tuples."""
    lines = text.splitlines(keepends=True)
    sections: list[tuple[str, int, str, int]] = []
    current_heading = "(preamble)"
    current_level = 0
    current_start = 1
    current_lines: list[str] = []
    in_fence = False

    for idx, line in enumerate(lines, start=1):
        stripped = line.rstrip("\r\n")
        if _FENCE_RE.match(stripped):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        if not in_fence:
            match = _HEADING_RE.match(stripped)
            if match:
                if current_lines:
                    sections.append(
                        (current_heading, current_level, "".join(current_lines), current_start)
                    )
                current_heading = match.group(2)
                current_level = len(match.group(1))
                current_start = idx
                current_lines = [line]
                continue

        current_lines.append(line)

    if current_lines:
        sections.append((current_heading, current_level, "".join(current_lines), current_start))

    return sections


def _find_large_code_blocks(text: str, max_code_block_lines: int) -> list[tuple[int, int]]:
    """Return (start_line, line_count) for fenced code blocks exceeding the limit."""
    blocks: list[tuple[int, int]] = []
    in_fence = False
    block_start = 0
    block_lines = 0

    for idx, line in enumerate(text.splitlines(), start=1):
        if _FENCE_RE.match(line):
            if not in_fence:
                in_fence = True
                block_start = idx
                block_lines = 0
            else:
                in_fence = False
                if block_lines > max_code_block_lines:
                    blocks.append((block_start, block_lines))
        elif in_fence:
            block_lines += 1

    return blocks


def lint_text(
    text: str,
    path: str = "CLAUDE.md",
    max_tokens: int = 1500,
    section_max_tokens: int = 400,
    max_code_block_lines: int = 30,
) -> LintReport:
    """Lint CLAUDE.md content and return a structured LintReport."""
    total_tokens = count_tokens(text)
    lines = text.splitlines()
    total_lines = len(lines)
    issues: list[LintIssue] = []

    if total_tokens > max_tokens:
        issues.append(
            LintIssue(
                severity="error",
                message=(
                    f"Total tokens ({total_tokens}) exceed budget ({max_tokens}). "
                    "Run split_claude_md to extract heavy sections into skills."
                ),
            )
        )
    elif total_tokens > int(max_tokens * 0.8):
        issues.append(
            LintIssue(
                severity="warn",
                message=f"Total tokens ({total_tokens}) are above 80% of budget ({max_tokens}).",
            )
        )

    if total_lines > 300:
        issues.append(
            LintIssue(
                severity="warn",
                message=f"File has {total_lines} lines (>300); consider trimming.",
            )
        )

    parsed = parse_sections(text)
    sections: list[SectionInfo] = []
    for heading, level, body, start_line in parsed:
        sec_tokens = count_tokens(body)
        sec_lines = len(body.splitlines())
        sections.append(
            SectionInfo(
                heading=heading,
                level=level,
                tokens=sec_tokens,
                lines=sec_lines,
                start_line=start_line,
            )
        )
        if level >= 2 and sec_tokens > section_max_tokens:
            issues.append(
                LintIssue(
                    severity="warn",
                    section=heading,
                    message=(
                        f"Section '{heading}' uses {sec_tokens} tokens (>{section_max_tokens}); "
                        "good candidate for a skill."
                    ),
                )
            )

    # Detect duplicate non-trivial instruction lines.
    normalized_counts = Counter(
        line.strip()
        for line in lines
        if len(line.strip()) >= 20
        and not _HEADING_RE.match(line.strip())
        and not _FENCE_RE.match(line.strip())
    )
    for dup_line, count in normalized_counts.items():
        if count > 1:
            preview = dup_line[:60] + ("..." if len(dup_line) > 60 else "")
            issues.append(
                LintIssue(
                    severity="warn",
                    message=f"Duplicate line ({count}x): '{preview}'",
                )
            )

    for start_line, block_lines in _find_large_code_blocks(text, max_code_block_lines):
        issues.append(
            LintIssue(
                severity="warn",
                message=(
                    f"Large code block at line {start_line} ({block_lines} lines > "
                    f"{max_code_block_lines}); move examples to skills or docs."
                ),
            )
        )

    severities = {i.severity for i in issues}
    status = "error" if "error" in severities else ("warn" if "warn" in severities else "ok")

    return LintReport(
        path=path,
        total_tokens=total_tokens,
        total_lines=total_lines,
        max_tokens=max_tokens,
        status=status,
        sections=sections,
        issues=issues,
    )


def lint_file(path: str | Path = "CLAUDE.md", max_tokens: int = 1500) -> LintReport:
    """Read a CLAUDE.md file from disk and lint it."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"File not found: {target}")
    return lint_text(target.read_text(encoding="utf-8"), path=str(target), max_tokens=max_tokens)
