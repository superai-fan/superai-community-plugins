"""Tests for state-machine-flow plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import state_machine_flow as mod  # noqa: E402


def _order_spec() -> dict:
    return {
        "initial": "draft",
        "states": ["draft", "pending", "approved", "cancelled"],
        "terminals": ["approved", "cancelled"],
        "transitions": [
            {"from": "draft", "event": "submit", "to": "pending", "actions": [{"op": "inc", "field": "submits", "value": 1}]},
            {
                "from": "pending",
                "event": "approve",
                "to": "approved",
                "guard": {"field": "amount", "op": "lte", "value": 1000},
                "guard_label": "amount<=1000",
            },
            {"from": "*", "event": "cancel", "to": "cancelled"},
        ],
    }


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-state-machine-flow"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compile_fsm_detects_unreachable() -> None:
    spec = {
        "initial": "a",
        "states": ["a", "b", "orphan"],
        "transitions": [{"from": "a", "event": "next", "to": "b"}],
    }
    res = mod.handle_tool("compile_fsm", {"spec": spec})
    assert res["ok"] is True
    assert res["result"]["unreachable_states"] == ["orphan"]
    assert res["result"]["terminals"] == ["b", "orphan"]


def test_compile_fsm_rejects_bad_state() -> None:
    bad = {"initial": "missing", "states": ["a"], "transitions": []}
    res = mod.handle_tool("compile_fsm", {"spec": bad})
    assert res["ok"] is False
    assert "Initial state" in res["error"]


def test_run_fsm_guards_and_audit_log() -> None:
    events = [
        {"event": "submit"},
        {"event": "approve", "data": {"amount": 2500}},
        {"event": "approve", "data": {"amount": 500}},
    ]
    res = mod.handle_tool("run_fsm", {"spec": _order_spec(), "events": events, "context": {"submits": 0}})
    assert res["ok"] is True
    assert res["result"]["final_state"] == "approved"
    assert res["result"]["is_terminal"] is True
    assert res["result"]["accepted_count"] == 2
    assert res["result"]["rejected_count"] == 1
    assert res["result"]["context"]["submits"] == 1
    assert res["result"]["audit_log"][1]["reason"] == "guard_rejected"


def test_run_fsm_wildcard_transition() -> None:
    res = mod.handle_tool("run_fsm", {"spec": _order_spec(), "events": [{"event": "cancel"}]})
    assert res["ok"] is True
    assert res["result"]["final_state"] == "cancelled"
    assert res["result"]["is_terminal"] is True


def test_export_mermaid() -> None:
    res = mod.handle_tool("export_mermaid", {"spec": _order_spec()})
    assert res["ok"] is True
    chart = res["result"]["mermaid"]
    assert "stateDiagram-v2" in chart
    assert "[*] --> draft" in chart
    assert "pending --> approved : approve [amount<=1000]" in chart
    assert "approved --> [*]" in chart


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "unknown", "--args", "{}"]) == 1
