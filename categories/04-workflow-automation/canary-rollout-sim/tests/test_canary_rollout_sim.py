"""Tests for canary-rollout-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import canary_rollout_sim as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-canary-rollout-sim"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_canary_metrics_pass_fail_inconclusive() -> None:
    ok = mod.evaluate_canary_metrics(
        {"requests": 2000, "errors": 10, "p95_ms": 100},
        {"requests": 2000, "errors": 11, "p95_ms": 105},
    )
    assert ok["verdict"] == "pass"

    fail = mod.evaluate_canary_metrics(
        {"requests": 2000, "errors": 10, "p95_ms": 100},
        {"requests": 2000, "errors": 50, "p95_ms": 160},
    )
    assert fail["verdict"] == "fail"
    assert fail["z_score"] > 2.0

    inc = mod.evaluate_canary_metrics({"requests": 20, "errors": 0}, {"requests": 20, "errors": 0}, min_requests=100)
    assert inc["verdict"] == "inconclusive"


def test_step_rollout_machine_transitions() -> None:
    p = mod.step_rollout_machine(0, "pass", steps_pct=[5, 25, 100])
    assert p["action"] == "promote"
    assert p["next_pct"] == 25.0

    done = mod.step_rollout_machine(2, "pass", steps_pct=[5, 25, 100])
    assert done["action"] == "complete"

    rb = mod.step_rollout_machine(1, "fail", steps_pct=[5, 25, 100])
    assert rb["action"] == "rollback"
    assert rb["next_pct"] == 0.0


def test_simulate_rollout_trace_rollback_and_complete() -> None:
    good = {"baseline": {"requests": 1000, "errors": 5, "p95_ms": 100}, "canary": {"requests": 1000, "errors": 5, "p95_ms": 102}}
    bad = {"baseline": {"requests": 1000, "errors": 5, "p95_ms": 100}, "canary": {"requests": 1000, "errors": 40, "p95_ms": 105}}

    rb = mod.simulate_rollout_trace([good, bad], steps_pct=[5, 25, 100])
    assert rb["final_status"] == "rolled_back"
    assert rb["ticks_evaluated"] == 2

    ok = mod.simulate_rollout_trace([good, good, good], steps_pct=[5, 25, 100])
    assert ok["final_status"] == "completed"


def test_compute_exposure_risk() -> None:
    risk = mod.compute_exposure_risk(total_rps=100, canary_error_rate=0.05, baseline_error_rate=0.01, steps_pct=[10, 50], stage_duration_min=1)
    assert risk["total_canary_requests"] == 3600.0
    assert risk["total_extra_errors"] == 144.0


def test_audit_canary_policy() -> None:
    bad = mod.audit_canary_policy({"steps_pct": [50, 100], "auto_rollback": False, "min_requests": 20})
    assert bad["verdict"] == "fail"
    codes = {f["code"] for f in bad["findings"]}
    assert {"large_initial_canary", "missing_auto_rollback", "low_sample_floor"}.issubset(codes)

    good = mod.audit_canary_policy({"steps_pct": [5, 20, 50, 100], "auto_rollback": True, "min_requests": 500, "max_latency_delta_pct": 15})
    assert good["verdict"] == "pass"


def test_step_rollout_machine_multi_tick_hold() -> None:
    h1 = mod.step_rollout_machine(0, "pass", steps_pct=[5, 25, 100], promote_after_passes=2, consecutive_pass=0)
    assert h1["action"] == "hold"
    assert h1["consecutive_pass"] == 1
    h2 = mod.step_rollout_machine(0, "pass", steps_pct=[5, 25, 100], promote_after_passes=2, consecutive_pass=1)
    assert h2["action"] == "promote"
    assert h2["next_pct"] == 25.0


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("step_rollout_machine", {"current_stage_index": 10, "verdict": "pass"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"baseline": {"requests": 500, "errors": 5, "p95_ms": 100}, "canary": {"requests": 500, "errors": 5, "p95_ms": 105}})
    assert mod.main(["--tool", "evaluate_canary_metrics", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "evaluate_canary_metrics", "--args", "{bad"]) == 2
