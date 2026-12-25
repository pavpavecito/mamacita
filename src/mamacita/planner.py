"""Repository tree scanner, planner prompt builder, and plan JSON parser."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "dist",
        "build",
    }
)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


@dataclass(slots=True)
class PlanStep:
    """A single step in an execution plan."""

    id: int
    title: str
    description: str
    role: str = "coder"
    files: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Plan:
    """Parsed coding plan with ordered steps."""

    summary: str
    steps: list[PlanStep]

    def to_dict(self) -> dict[str, Any]:
        """Convert plan to a JSON-serializable dictionary."""
        return asdict(self)


def scan_repo_tree(root: str | Path = ".", max_depth: int = 3, max_entries: int = 200) -> str:
    """Return a compact, deterministic directory tree string for the repository."""
    root_path = Path(root).resolve()
    if not root_path.exists():
        raise FileNotFoundError(f"Repository root not found: {root_path}")

    lines: list[str] = [f"{root_path.name}/"]
    count = 0

    def _walk(directory: Path, prefix: str, depth: int) -> None:
        nonlocal count
        if depth > max_depth or count >= max_entries:
            return
        try:
            entries = sorted(
                (p for p in directory.iterdir() if p.name not in SKIP_DIRS),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return

        for idx, entry in enumerate(entries):
            if count >= max_entries:
                lines.append(f"{prefix}... (truncated)")
                return
            is_last = idx == len(entries) - 1
            connector = "`-- " if is_last else "|-- "
            suffix = "/" if entry.is_dir() else ""
            lines.append(f"{prefix}{connector}{entry.name}{suffix}")
            count += 1
            if entry.is_dir() and depth < max_depth:
                extension = "    " if is_last else "|   "
                _walk(entry, prefix + extension, depth + 1)

    _walk(root_path, "", 1)
    return "\n".join(lines)


def build_planner_prompt(
    task: str,
    repo_tree: str,
    context: str = "",
    roles: list[str] | None = None,
) -> str:
    """Build the system/user prompt instructing the planner to emit strict JSON."""
    role_choices = " | ".join(roles) if roles else "architect | coder | reviewer | fast"
    extra = f"\nAdditional context:\n{context.strip()}\n" if context.strip() else ""
    return (
        "You are a senior software architect. Break the task into ordered, minimal steps.\n"
        "Respond with ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "summary": "Brief one-sentence overview",\n'
        '  "steps": [\n'
        "    {\n"
        '      "id": 1,\n'
        '      "title": "Short step title",\n'
        '      "description": "Concrete implementation instructions",\n'
        f'      "role": "{role_choices}",\n'
        '      "files": ["relative/path.py"]\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        f"Task:\n{task.strip()}\n\n"
        f"Repository tree:\n{repo_tree}\n"
        f"{extra}"
    )


def parse_plan_json(raw: str) -> Plan:
    """Extract and validate a Plan from raw LLM output."""
    text = raw.strip()
    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1)
    elif not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Planner output is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Planner JSON root must be an object.")

    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("Planner JSON must contain a non-empty 'steps' list.")

    steps: list[PlanStep] = []
    for idx, item in enumerate(raw_steps, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Step {idx} must be a JSON object.")
        title = str(item.get("title", "")).strip()
        description = str(item.get("description", "")).strip()
        if not title or not description:
            raise ValueError(f"Step {idx} must include non-empty 'title' and 'description'.")
        role = str(item.get("role", "coder")).strip().lower() or "coder"
        raw_files = item.get("files") or []
        files = [str(f) for f in raw_files] if isinstance(raw_files, list) else []
        step_id = item.get("id")
        steps.append(
            PlanStep(
                id=int(step_id) if isinstance(step_id, int) else idx,
                title=title,
                description=description,
                role=role,
                files=files,
            )
        )

    summary = str(data.get("summary", "")).strip() or f"Plan with {len(steps)} step(s)"
    return Plan(summary=summary, steps=steps)
