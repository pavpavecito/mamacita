"""mamacita: Pre-flight token optimizer and plan-first multi-model router."""

from mamacita.linter import LintIssue, LintReport, SectionInfo, lint_file, lint_text
from mamacita.planner import Plan, PlanStep, build_planner_prompt, parse_plan_json, scan_repo_tree
from mamacita.router import (
    ModelTarget,
    RouterConfig,
    call_openai_compatible,
    load_config,
    plan_and_route,
    select_model,
)
from mamacita.splitter import ExtractedSkill, SplitResult, split_file, split_text
from mamacita.tokens import count_tokens

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "count_tokens",
    "LintIssue",
    "LintReport",
    "SectionInfo",
    "lint_file",
    "lint_text",
    "ExtractedSkill",
    "SplitResult",
    "split_file",
    "split_text",
    "Plan",
    "PlanStep",
    "build_planner_prompt",
    "parse_plan_json",
    "scan_repo_tree",
    "ModelTarget",
    "RouterConfig",
    "call_openai_compatible",
    "load_config",
    "plan_and_route",
    "select_model",
]
