"""Tests for playbook-step-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import playbook_step_sim as mod


def _sample_playbook() -> dict:
    return {
        "name": "drain-and-verify",
        "entry": "gate",
        "steps": [
            {"id": "gate", "kind": "manual_gate", "action": "confirm_change", "on_success": "drain"},
            {"id": "drain", "kind": "command", "action": "drain_worker", "destructive": True, "timeout_sec": 60, "on_success": "check", "on_failure": "rb"},
            {"id": "check", "kind": "verify", "action": "check_health", "timeout_sec": 30, "precondition": {"env": "prod"}, "on_success": "END", "on_failure": "rb"},
            {"id": "rb", "kind": "rollback", "action": "restore_worker", "on_success": "END"},
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-playbook-step-sim"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_playbook_valid_and_invalid() -> None:
    ok = mod.validate_playbook(_sample_playbook())
    assert ok["valid"] is True
    assert ok["unreachable_steps"] == []

    bad = mod.validate_playbook({"name": "bad", "steps": [{"id": "a", "kind": "magic", "on_success": "ghost"}]})
    assert bad["valid"] is False
    assert len(bad["errors"]) >= 2


def test_simulate_playbook_blocked_on_gate_and_success() -> None:
    blocked = mod.simulate_playbook(_sample_playbook(), context={"env": "prod"}, gate_approvals={"gate": False})
    assert blocked["final_status"] == "blocked_on_gate"

    ok = mod.simulate_playbook(_sample_playbook(), context={"env": "prod"}, gate_approvals={"gate": True})
    assert ok["final_status"] == "succeeded"
    assert ok["executed_steps"] == 3


def test_simulate_playbook_precondition_skip_and_rollback() -> None:
    skipped = mod.simulate_playbook(_sample_playbook(), context={"env": "staging"}, gate_approvals={"gate": True})
    assert skipped["final_status"] == "succeeded"
    assert skipped["trace"][2]["status"] == "skipped"

    rb = mod.simulate_playbook(_sample_playbook(), context={"env": "prod"}, gate_approvals={"gate": True}, step_outcomes={"check": "fail"})
    assert rb["final_status"] == "rolled_back"
    assert rb["rollback_executed"] is True


def test_simulate_playbook_loop_limit() -> None:
    loop_pb = {"name": "loop", "steps": [{"id": "a", "kind": "command", "on_success": "a"}]}
    res = mod.simulate_playbook(loop_pb, max_steps=5)
    assert res["final_status"] == "loop_limit"


def test_trace_failure_paths() -> None:
    tr = mod.trace_failure_paths(_sample_playbook(), context={"env": "prod"})
    assert tr["tested_count"] == 2
    assert tr["rollback_covered_count"] == 2
    assert tr["loop_detected"] is False


def test_render_checklist() -> None:
    ck = mod.render_checklist(_sample_playbook())
    assert ck["step_count"] == 4
    assert "- [ ] **1. [manual_gate] `gate`**" in ck["markdown"]


def test_audit_playbook_safety() -> None:
    bad = mod.audit_playbook_safety({"name": "bare", "steps": [{"id": "x", "kind": "command", "destructive": True}]})
    assert bad["verdict"] == "fail"
    codes = {f["code"] for f in bad["findings"]}
    assert {"missing_verify_step", "missing_rollback_step", "destructive_without_gate"}.issubset(codes)

    good = mod.audit_playbook_safety(_sample_playbook())
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_playbook", {"playbook": {"steps": []}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"playbook": _sample_playbook()})
    assert mod.main(["--tool", "render_checklist", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "validate_playbook", "--args", "{bad"]) == 2
