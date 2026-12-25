"""Tests for CLAUDE.md -> .claude/skills/<slug>/SKILL.md splitter."""

from pathlib import Path

from mamacita.splitter import slugify, split_file, split_text


def test_slugify_normalizes_headings() -> None:
    assert slugify("API & Auth Guidelines!") == "api-auth-guidelines"
    assert slugify("   ") == "section"


def test_split_text_dry_run_does_not_write(tmp_path: Path) -> None:
    heavy = " ".join(["guideline"] * 220)
    md = (
        "# Project\n\n"
        "## Quick Rules\nKeep it simple.\n\n"
        "## Testing Standards\n"
        f"{heavy}\n"
    )
    out_dir = tmp_path / ".claude" / "skills"
    result = split_text(md, output_dir=out_dir, min_tokens=100, dry_run=True)

    assert result.dry_run is True
    assert len(result.skills_created) == 1
    assert result.skills_created[0].slug == "testing-standards"
    assert result.saved_tokens > 0
    assert "## Extracted Skills" in result.new_claude_md
    assert "## Quick Rules" in result.new_claude_md
    assert not out_dir.exists()


def test_split_file_writes_skills_and_handles_collisions(tmp_path: Path) -> None:
    heavy = " ".join(["detail"] * 200)
    md = (
        "# Root\n\n"
        "## Deployment\n"
        f"{heavy}\n\n"
        "## Deployment\n"
        f"{heavy}\n"
    )
    claude_md = tmp_path / "CLAUDE.md"
    claude_md.write_text(md, encoding="utf-8")
    out_dir = tmp_path / ".claude" / "skills"

    result = split_file(claude_md, output_dir=out_dir, min_tokens=100, dry_run=False)
    assert len(result.skills_created) == 2
    slugs = [s.slug for s in result.skills_created]
    assert slugs == ["deployment", "deployment-2"]

    first_skill = out_dir / "deployment" / "SKILL.md"
    second_skill = out_dir / "deployment-2" / "SKILL.md"
    assert first_skill.exists()
    assert second_skill.exists()
    assert first_skill.read_text(encoding="utf-8").startswith("---\nname: deployment\n")

    updated = claude_md.read_text(encoding="utf-8")
    assert "## Extracted Skills" in updated
    assert len(updated) < len(md)
