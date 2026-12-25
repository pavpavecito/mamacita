"""Tests for repo scanning, plan JSON parsing, config loading, and model routing."""

import json
from pathlib import Path

import httpx
import pytest

from mamacita.planner import parse_plan_json, scan_repo_tree
from mamacita.router import load_config, plan_and_route, select_model


def test_scan_repo_tree_skips_ignored_dirs(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("x", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print(1)", encoding="utf-8")

    tree = scan_repo_tree(tmp_path)
    assert "src/" in tree
    assert "app.py" in tree
    assert ".git" not in tree


def test_parse_plan_json_fenced_and_invalid() -> None:
    fenced = """Here is the plan:
```json
{
  "summary": "Add health endpoint",
  "steps": [
    {"id": 1, "title": "Add route", "description": "Add /health", "role": "coder", "files": ["app.py"]}
  ]
}
```"""
    plan = parse_plan_json(fenced)
    assert plan.summary == "Add health endpoint"
    assert len(plan.steps) == 1
    assert plan.steps[0].role == "coder"
    assert plan.steps[0].files == ["app.py"]

    with pytest.raises(ValueError):
        parse_plan_json("not json at all")


def test_load_config_and_select_model(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "planner_role: architect\n"
        "default_role: coder\n"
        "models:\n"
        "  architect:\n"
        "    base_url: https://example.com/v1\n"
        "    model: arch-1\n"
        "  coder:\n"
        "    base_url: https://example.com/v1\n"
        "    model: code-1\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert select_model("architect", cfg).model == "arch-1"
    assert select_model("unknown_role", cfg).model == "code-1"


def test_load_config_planner_and_routes_schema(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "planner:\n"
        "  provider: gemini\n"
        "  base_url: https://generativelanguage.googleapis.com/v1beta/openai\n"
        "  api_key_env: GEMINI_API_KEY\n"
        "  model: gemini-4-hydrogen\n"
        "routes:\n"
        "  coding:\n"
        "    provider: gemini\n"
        "    base_url: https://generativelanguage.googleapis.com/v1beta/openai\n"
        "    api_key_env: GEMINI_API_KEY\n"
        "    model: gemini-4-hydrogen\n"
        "  default:\n"
        "    provider: gemini\n"
        "    base_url: https://generativelanguage.googleapis.com/v1beta/openai\n"
        "    api_key_env: GEMINI_API_KEY\n"
        "    model: gemini-4-hydrogen\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert cfg.planner is not None
    assert cfg.planner.model == "gemini-4-hydrogen"
    assert cfg.planner.provider == "gemini"
    assert select_model("coding", cfg).model == "gemini-4-hydrogen"
    assert select_model("unknown", cfg).name == "default"


def test_plan_and_route_with_mock_http(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("def main(): pass\n", encoding="utf-8")
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "planner_role: architect\n"
        "default_role: coder\n"
        "models:\n"
        "  architect:\n"
        "    base_url: https://mock.local/v1\n"
        "    api_key: test-key\n"
        "    model: planner-model\n"
        "  coder:\n"
        "    base_url: https://mock.local/v1\n"
        "    api_key: test-key\n"
        "    model: coder-model\n",
        encoding="utf-8",
    )

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        calls.append(payload["model"])
        if payload["model"] == "planner-model":
            content = json.dumps(
                {
                    "summary": "Implement feature",
                    "steps": [
                        {
                            "id": 1,
                            "title": "Write code",
                            "description": "Update main.py",
                            "role": "coder",
                            "files": ["main.py"],
                        }
                    ],
                }
            )
        else:
            content = "Implemented main.py"
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        plan_only = plan_and_route(
            task="Add greeting",
            repo_root=tmp_path,
            config_path=cfg_path,
            execute=False,
            client=client,
        )
        assert plan_only["executed"] is False
        assert plan_only["steps"][0]["routed_to"]["model"] == "coder-model"
        assert calls == ["planner-model"]

        calls.clear()
        executed = plan_and_route(
            task="Add greeting",
            repo_root=tmp_path,
            config_path=cfg_path,
            execute=True,
            client=client,
        )
        assert executed["executed"] is True
        assert executed["steps"][0]["output"] == "Implemented main.py"
        assert calls == ["planner-model", "coder-model"]
