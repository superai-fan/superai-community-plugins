"""Tests for agent-tool-planner plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import agent_tool_planner as mod  # noqa: E402


TOOLS = [
    {
        "name": "fetch_metrics",
        "description": "Read latency and error metrics for a service",
        "estimated_cost": 0.5,
        "risk_level": "low",
        "mutating": False,
        "inputSchema": {
            "type": "object",
            "required": ["service"],
            "properties": {"service": {"type": "string", "minLength": 1}},
        },
    },
    {
        "name": "deploy_config",
        "description": "Update and deploy service configuration",
        "estimated_cost": 2.5,
        "risk_level": "high",
        "mutating": True,
        "rollback_tool": "revert_config",
        "inputSchema": {
            "type": "object",
            "required": ["service", "version"],
            "properties": {
                "service": {"type": "string"},
                "version": {"type": "integer", "minimum": 1},
            },
        },
    },
]


def test_manifest_schema() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-agent-tool-planner"
    assert manifest["slug"] == "agent-tool-planner"
    assert manifest["category"] == "AGI 架构探索"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_plan_tool_calls_happy_path_and_rollback() -> None:
    res = mod.handle_tool("plan_tool_calls", {
        "goal": "Roll out v2 config",
        "tools": TOOLS,
        "budget_limit": 5.0,
        "steps": [
            {"intent": "read latency metrics", "arguments": {"service": "api"}},
            {"intent": "deploy service configuration", "arguments": {"service": "api", "version": 2}},
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["preflight_ok"] is True
    assert out["max_risk_level"] == "high"
    assert out["requires_approval"] is True
    assert out["total_estimated_cost"] == 3.0
    assert out["rollback_plan"]["fully_automated"] is True
    assert out["rollback_plan"]["actions"][0]["rollback_tool"] == "revert_config"
    assert "Action 1: fetch_metrics" in out["react_trace"]


def test_preflight_catches_missing_required_and_budget() -> None:
    res = mod.handle_tool("plan_tool_calls", {
        "goal": "Bad rollout",
        "tools": TOOLS,
        "budget_limit": 1.0,
        "steps": [
            {"tool": "deploy_config", "arguments": {"service": "api"}},
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["preflight_ok"] is False
    assert out["over_budget"] is True
    assert any("version" in e for e in out["planned_steps"][0]["errors"])


def test_validate_tool_call_types_and_enums() -> None:
    res = mod.handle_tool("validate_tool_call", {
        "tool": "set_mode",
        "arguments": {"mode": "turbo", "retries": "3", "extra": True},
        "schema": {
            "type": "object",
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["safe", "fast"]},
                "retries": {"type": "integer", "minimum": 0},
            },
        },
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["valid"] is False
    assert len(out["errors"]) == 2
    assert len(out["warnings"]) == 1


def test_build_rollback_manual_fallback() -> None:
    res = mod.handle_tool("build_rollback_plan", {
        "planned_steps": [
            {"step": 1, "tool": "read_only", "mutating": False, "risk_level": "low"},
            {"step": 2, "tool": "delete_bucket", "mutating": True, "risk_level": "high"},
        ],
    })
    assert res["ok"] is True
    out = res["result"]
    assert out["rollback_needed"] is True
    assert out["fully_automated"] is False
    assert out["step_count"] == 1


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("plan_tool_calls", {"goal": "", "tools": TOOLS})["ok"] is False
    assert mod.handle_tool("plan_tool_calls", {"goal": "x", "tools": []})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool", "validate_tool_call",
        "--args", json.dumps({
            "tool": "ping",
            "arguments": {"target": "local"},
            "schema": {"type": "object", "required": ["target"], "properties": {"target": {"type": "string"}}},
        }),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["valid"] is True
