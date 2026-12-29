"""Tests for saga-compensate-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saga_compensate_sim as mod


def _order_saga() -> list[dict]:
    return [
        {"id": "reserve", "forward": "reserve_stock", "compensate": "release_stock", "duration_ms": 100, "idempotent": True},
        {"id": "charge", "forward": "charge_card", "compensate": "refund_card", "duration_ms": 150, "idempotent": True},
        {"id": "ship", "forward": "create_shipment", "compensate": "cancel_shipment", "duration_ms": 200, "idempotent": True},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-saga-compensate-sim"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_validate_saga_valid_and_warnings() -> None:
    ok = mod.validate_saga(_order_saga())
    assert ok["valid"] is True
    assert ok["compensatable_count"] == 3

    bad = mod.validate_saga([
        {"id": "a", "forward": "fa", "pivot": True, "compensate": "ca"},
        {"id": "b", "forward": "fb", "pivot": True},
    ])
    assert bad["valid"] is False


def test_simulate_saga_happy_path() -> None:
    res = mod.simulate_saga(_order_saga())
    assert res["final_status"] == "completed"
    assert res["completed_steps"] == ["reserve", "charge", "ship"]
    assert res["total_elapsed_ms"] == 450.0


def test_simulate_saga_reverse_compensation() -> None:
    res = mod.simulate_saga(_order_saga(), fail_at_step="ship")
    assert res["final_status"] == "compensated"
    assert res["compensated_steps"] == ["charge", "reserve"]
    assert res["total_elapsed_ms"] == 700.0


def test_simulate_saga_compensation_failure_and_retries() -> None:
    cf = mod.simulate_saga(_order_saga(), fail_at_step="ship", fail_compensate_at="charge")
    assert cf["final_status"] == "compensation_failed"
    assert cf["compensation_failed_at"] == "charge"

    ret = mod.simulate_saga(_order_saga(), step_retries={"charge": 2}, fail_counts={"charge": 2})
    assert ret["final_status"] == "completed"
    charge_attempts = [t for t in ret["timeline"] if t["step"] == "charge"]
    assert len(charge_attempts) == 3


def test_simulate_saga_pivot_forward_recovery() -> None:
    steps = [
        {"id": "reserve", "forward": "reserve_stock", "compensate": "release_stock", "idempotent": True},
        {"id": "commit", "forward": "commit_order", "pivot": True, "idempotent": True},
        {"id": "notify", "forward": "send_notice", "retryable": True, "idempotent": True},
    ]
    res = mod.simulate_saga(steps, fail_at_step="notify")
    assert res["final_status"] == "forward_recovery_required"
    assert res["passed_pivot"] is True
    assert res["compensated_steps"] == []


def test_audit_idempotency_flags_gaps() -> None:
    risky = [
        {"id": "s1", "forward": "f1", "compensate": "c1", "idempotent": False, "compensate_idempotent": False, "max_retries": 2},
        {"id": "s2", "forward": "f2", "idempotent": False},
    ]
    rep = mod.audit_idempotency(risky)
    assert rep["verdict"] == "fail"
    codes = {f["code"] for f in rep["findings"]}
    assert {"forward_not_idempotent", "compensate_not_idempotent", "missing_compensation"}.issubset(codes)

    clean = mod.audit_idempotency(_order_saga())
    assert clean["verdict"] == "pass"


def test_compute_rollback_plan() -> None:
    plan = mod.compute_rollback_plan(_order_saga(), fail_at_step="ship")
    assert plan["mode"] == "reverse_rollback"
    assert [r["step"] for r in plan["rollback_steps"]] == ["charge", "reserve"]
    assert plan["estimated_rollback_ms"] == 250.0


def test_compare_failure_scenarios() -> None:
    sweep = mod.compare_failure_scenarios(_order_saga())
    assert sweep["scenario_count"] == 4
    assert sweep["worst_case_scenario"] == "fail_ship"
    assert sweep["worst_case_elapsed_ms"] == 700.0


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_saga", {"steps": _order_saga(), "fail_at_step": "missing"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"steps": _order_saga(), "fail_at_step": "charge"})
    assert mod.main(["--tool", "compute_rollback_plan", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["estimated_rollback_ms"] == 100.0

    assert mod.main(["--tool", "validate_saga", "--args", "{bad"]) == 2
