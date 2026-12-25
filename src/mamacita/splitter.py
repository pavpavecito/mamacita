"""Split oversized CLAUDE.md sections into .claude/skills/<slug>/SKILL.md files."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from mamacita.linter import parse_sections
from mamacita.tokens import count_tokens

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


@dataclass(slots=True)
class ExtractedSkill:
    """Metadata for a single extracted skill file."""

    slug: str
    heading: str
    path: str
    tokens: int
    content: str


@dataclass(slots=True)
class SplitResult:
    """Result of splitting a CLAUDE.md file into skills."""

    original_tokens: int
    new_tokens: int
    saved_tokens: int
    skills_created: list[ExtractedSkill]
    new_claude_md: str
    dry_run: bool

    def to_dict(self) -> dict[str, Any]:
        """Convert result to a JSON-serializable dictionary."""
        return asdict(self)


def slugify(text: str) -> str:
    """Convert a section heading into a safe kebab-case skill slug."""
    slug = _NON_ALNUM_RE.sub("-", text.lower()).strip("-")
    return slug or "section"


def _unique_slug(base: str, used: set[str]) -> str:
    """Return a unique slug by appending a numeric suffix on collision."""
    if base not in used:
        used.add(base)
        return base
    idx = 2
    while f"{base}-{idx}" in used:
        idx += 1
    candidate = f"{base}-{idx}"
    used.add(candidate)
    return candidate


def _format_skill_md(slug: str, heading: str, body: str) -> str:
    """Wrap an extracted section in SKILL.md frontmatter."""
    clean_body = body.strip()
    return (
        "---\n"
        f"name: {slug}\n"
        f"description: Instructions for {heading} extracted from CLAUDE.md.\n"
        "---\n\n"
        f"{clean_body}\n"
    )


def split_text(
    text: str,
    output_dir: str | Path = ".claude/skills",
    min_tokens: int = 150,
    dry_run: bool = False,
) -> SplitResult:
    """Extract heavy level >= 2 sections into SKILL.md files and return a slim CLAUDE.md."""
    original_tokens = count_tokens(text)
    out_root = Path(output_dir)
    sections = parse_sections(text)

    kept_parts: list[str] = []
    skills_created: list[ExtractedSkill] = []
    used_slugs: set[str] = set()

    for heading, level, body, _start_line in sections:
        sec_tokens = count_tokens(body)
        if level >= 2 and sec_tokens >= min_tokens:
            slug = _unique_slug(slugify(heading), used_slugs)
            skill_path = out_root / slug / "SKILL.md"
            skill_content = _format_skill_md(slug, heading, body)
            if not dry_run:
                skill_path.parent.mkdir(parents=True, exist_ok=True)
                skill_path.write_text(skill_content, encoding="utf-8")
            skills_created.append(
                ExtractedSkill(
                    slug=slug,
                    heading=heading,
                    path=skill_path.as_posix(),
                    tokens=sec_tokens,
                    content=skill_content,
                )
            )
        else:
            kept_parts.append(body.rstrip())

    if skills_created:
        index_lines = [
            "## Extracted Skills",
            "",
            "Detailed instructions were moved to modular skills:",
        ]
        for skill in skills_created:
            index_lines.append(f"- `{skill.heading}` -> `{skill.path}` (/{skill.slug})")
        kept_parts.append("\n".join(index_lines))

    new_claude_md = "\n\n".join(part for part in kept_parts if part.strip()).strip()
    if new_claude_md:
        new_claude_md += "\n"

    new_tokens = count_tokens(new_claude_md)
    saved_tokens = max(0, original_tokens - new_tokens)

    return SplitResult(
        original_tokens=original_tokens,
        new_tokens=new_tokens,
        saved_tokens=saved_tokens,
        skills_created=skills_created,
        new_claude_md=new_claude_md,
        dry_run=dry_run,
    )


def split_file(
    path: str | Path = "CLAUDE.md",
    output_dir: str | Path = ".claude/skills",
    min_tokens: int = 150,
    dry_run: bool = False,
) -> SplitResult:
    """Read CLAUDE.md, extract heavy sections to skills, and optionally overwrite CLAUDE.md."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"File not found: {target}")

    result = split_text(
        target.read_text(encoding="utf-8"),
        output_dir=output_dir,
        min_tokens=min_tokens,
        dry_run=dry_run,
    )
    if not dry_run and result.skills_created:
        target.write_text(result.new_claude_md, encoding="utf-8")
    return result
