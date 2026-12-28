"""Configurable model registry and deterministic task planner."""

from __future__ import annotations

import os
from typing import Any

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
API_KEY_ENV = "NVIDIA_API_KEY"

ROLE_REGISTRY: dict[str, dict[str, str]] = {
    "architect": {
        "model": "deepseek-ai/deepseek-r1",
        "fallback_model": "meta/llama-3.3-70b-instruct",
        "purpose": "System design, task decomposition, and interface contracts",
    },
    "coder": {
        "model": "qwen/qwen2.5-coder-32b-instruct",
        "fallback_model": "meta/llama-3.3-70b-instruct",
        "purpose": "Implementation, refactoring, and bug fixes",
    },
    "reviewer": {
        "model": "meta/llama-3.3-70b-instruct",
        "fallback_model": "meta/llama-3.1-8b-instruct",
        "purpose": "Code review, edge-case checks, and constraint verification",
    },
    "fast": {
        "model": "meta/llama-3.1-8b-instruct",
        "fallback_model": "meta/llama-3.3-70b-instruct",
        "purpose": "Quick summaries, formatting, and lightweight checks",
    },
}


def get_base_url() -> str:
    return os.environ.get("MAMACITA_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def get_model_config(role: str, model_override: str | None = None) -> dict[str, str]:
    if role not in ROLE_REGISTRY:
        valid = ", ".join(sorted(ROLE_REGISTRY))
        raise ValueError(f"Unknown role '{role}'. Expected one of: {valid}")
    entry = ROLE_REGISTRY[role]
    env_model = os.environ.get(f"MAMACITA_MODEL_{role.upper()}")
    model = model_override or env_model or entry["model"]
    return {
        "role": role,
        "model": model,
        "fallback_model": entry["fallback_model"],
        "base_url": get_base_url(),
    }


def list_models_info() -> dict[str, Any]:
    base_url = get_base_url()
    api_key_set = bool(os.environ.get(API_KEY_ENV, "").strip())
    roles = {
        role: {
            "model": get_model_config(role)["model"],
            "fallback_model": cfg["fallback_model"],
            "purpose": cfg["purpose"],
        }
        for role, cfg in ROLE_REGISTRY.items()
    }
    return {
        "base_url": base_url,
        "api_key_env": API_KEY_ENV,
        "api_key_set": api_key_set,
        "roles": roles,
    }


def build_plan(goal: str, constraints: str = "") -> dict[str, Any]:
    """Deterministically break a goal into ordered role-assigned subtasks."""
    clean_goal = goal.strip()
    if not clean_goal:
        raise ValueError("goal must not be empty")
    clean_constraints = constraints.strip()
    constraint_note = f" Constraints: {clean_constraints}." if clean_constraints else ""

    subtasks = [
        {
            "step": 1,
            "role": "architect",
            "title": "Design scope and interfaces",
            "prompt": f"Define the minimal architecture, files, and edge cases for: {clean_goal}.{constraint_note}",
        },
        {
            "step": 2,
            "role": "coder",
            "title": "Implement core solution",
            "prompt": f"Implement the approved design cleanly for: {clean_goal}.{constraint_note}",
        },
        {
            "step": 3,
            "role": "reviewer",
            "title": "Verify logic and constraints",
            "prompt": f"Review implementation, tests, and edge cases against goal: {clean_goal}.{constraint_note}",
        },
    ]

    lowered = clean_goal.lower()
    if any(k in lowered for k in ("doc", "readme", "summar", "format", "changelog")):
        subtasks.append(
            {
                "step": 4,
                "role": "fast",
                "title": "Polish documentation and summary",
                "prompt": f"Draft concise user-facing summary/docs for: {clean_goal}.{constraint_note}",
            }
        )

    return {
        "goal": clean_goal,
        "constraints": clean_constraints,
        "subtasks": subtasks,
    }
