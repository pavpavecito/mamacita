"""Configuration loader, role-based model router, and OpenAI-compatible API caller."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import yaml

from mamacita.planner import build_planner_prompt, parse_plan_json, scan_repo_tree


@dataclass(slots=True)
class ModelTarget:
    """Endpoint and model parameters for a routing role."""

    name: str
    base_url: str
    model: str
    provider: str = "openai"
    api_key_env: str = "OPENAI_API_KEY"
    api_key: str | None = None
    max_tokens: int = 2048
    temperature: float = 0.2


@dataclass(slots=True)
class RouterConfig:
    """Routing configuration mapping roles to model targets."""

    planner_role: str = "architect"
    default_role: str = "coder"
    models: dict[str, ModelTarget] = field(default_factory=dict)
    planner: ModelTarget | None = None


def _parse_target(name: str, entry: dict[str, Any]) -> ModelTarget:
    """Build a ModelTarget from a YAML mapping."""
    return ModelTarget(
        name=name,
        base_url=str(entry.get("base_url", "https://api.openai.com/v1")),
        model=str(entry["model"]),
        provider=str(entry.get("provider", "openai")),
        api_key_env=str(entry.get("api_key_env", "OPENAI_API_KEY")),
        api_key=entry.get("api_key"),
        max_tokens=int(entry.get("max_tokens", 2048)),
        temperature=float(entry.get("temperature", 0.2)),
    )


def _default_config() -> RouterConfig:
    """Return built-in fallback routing configuration."""
    return RouterConfig(
        planner_role="architect",
        default_role="coder",
        models={
            "architect": ModelTarget(
                name="architect",
                base_url="https://api.openai.com/v1",
                model="gpt-4o",
                api_key_env="OPENAI_API_KEY",
                max_tokens=2048,
                temperature=0.2,
            ),
            "coder": ModelTarget(
                name="coder",
                base_url="https://api.openai.com/v1",
                model="gpt-4o-mini",
                api_key_env="OPENAI_API_KEY",
                max_tokens=4096,
                temperature=0.1,
            ),
        },
    )


def load_config(path: str | Path | None = None) -> RouterConfig:
    """Load RouterConfig from explicit path, MAMACITA_CONFIG, ./config.yaml, or defaults."""
    candidate: Path | None = None
    if path is not None:
        candidate = Path(path)
        if not candidate.exists():
            raise FileNotFoundError(f"Config file not found: {candidate}")
    else:
        env_path = os.environ.get("MAMACITA_CONFIG")
        if env_path and Path(env_path).exists():
            candidate = Path(env_path)
        elif Path("config.yaml").exists():
            candidate = Path("config.yaml")

    if candidate is None:
        return _default_config()

    raw = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid YAML config in {candidate}: expected mapping.")

    raw_models = raw.get("routes") or raw.get("models") or {}
    models: dict[str, ModelTarget] = {}
    for role_name, entry in raw_models.items():
        if isinstance(entry, dict) and "model" in entry:
            key = str(role_name).lower()
            models[key] = _parse_target(key, entry)

    raw_planner = raw.get("planner")
    planner_target = (
        _parse_target("planner", raw_planner)
        if isinstance(raw_planner, dict) and "model" in raw_planner
        else None
    )

    if not models and planner_target is None:
        return _default_config()

    default_fallback = "default" if "default" in models else "coder"
    return RouterConfig(
        planner_role=str(raw.get("planner_role", "architect")).lower(),
        default_role=str(raw.get("default_role", default_fallback)).lower(),
        models=models,
        planner=planner_target,
    )


def select_model(role: str, config: RouterConfig) -> ModelTarget:
    """Select the ModelTarget for a given step role, falling back to default_role."""
    if not config.models:
        raise ValueError("RouterConfig has no models configured.")
    key = role.strip().lower()
    if key in config.models:
        return config.models[key]
    if config.default_role in config.models:
        return config.models[config.default_role]
    return next(iter(config.models.values()))


def call_openai_compatible(
    target: ModelTarget,
    messages: list[dict[str, str]],
    client: httpx.Client | None = None,
    timeout: float = 60.0,
) -> str:
    """Call an OpenAI-compatible /chat/completions endpoint and return the text reply."""
    api_key = target.api_key or os.environ.get(target.api_key_env, "")
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    url = f"{target.base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": target.model,
        "messages": messages,
        "max_tokens": target.max_tokens,
        "temperature": target.temperature,
    }

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout)
    try:
        response = http.post(url, json=payload, headers=headers)
        response.raise_for_status()
        body = response.json()
    finally:
        if owns_client:
            http.close()

    choices = body.get("choices") or []
    if not choices:
        raise ValueError(f"Empty choices returned from {target.model} at {url}.")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str):
        raise ValueError(f"Missing string content in response from {target.model}.")
    return content


def plan_and_route(
    task: str,
    repo_root: str | Path = ".",
    config_path: str | Path | None = None,
    execute: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Generate a coding plan for task, route each step, and optionally execute steps."""
    config = load_config(config_path)
    tree = scan_repo_tree(repo_root)
    roles = list(config.models.keys()) if config.models else None
    planner_prompt = build_planner_prompt(task, tree, roles=roles)

    planner_target = config.planner or select_model(config.planner_role, config)
    raw_plan = call_openai_compatible(
        planner_target,
        messages=[{"role": "user", "content": planner_prompt}],
        client=client,
    )
    plan = parse_plan_json(raw_plan)

    routed_steps: list[dict[str, Any]] = []
    prior_outputs: list[str] = []

    for step in plan.steps:
        target = select_model(step.role, config)
        step_info: dict[str, Any] = {
            "id": step.id,
            "title": step.title,
            "description": step.description,
            "role": step.role,
            "files": step.files,
            "routed_to": {
                "target": target.name,
                "model": target.model,
                "base_url": target.base_url,
            },
        }
        if execute:
            context_block = "\n\n".join(prior_outputs)
            step_prompt = (
                f"Task: {task}\n"
                f"Step {step.id}: {step.title}\n"
                f"Instructions: {step.description}\n"
                f"Files: {', '.join(step.files) if step.files else 'N/A'}\n"
            )
            if context_block:
                step_prompt += f"\nPrevious step outputs:\n{context_block}\n"
            output = call_openai_compatible(
                target,
                messages=[{"role": "user", "content": step_prompt}],
                client=client,
            )
            step_info["output"] = output
            prior_outputs.append(f"Step {step.id} ({step.title}):\n{output}")

        routed_steps.append(step_info)

    return {
        "summary": plan.summary,
        "planner_model": planner_target.model,
        "executed": execute,
        "steps": routed_steps,
    }
