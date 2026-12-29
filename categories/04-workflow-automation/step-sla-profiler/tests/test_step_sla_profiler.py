"""Tests for step-sla-profiler plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import step_sla_profiler as mod


def _sample_durations() -> dict[str, list[float]]:
    return {
        "fetch": [100, 105, 110, 115, 500],
        "transform": [20, 22, 21, 24, 23],
        "persist": [50, 55, 52, 60, 58],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-step-sla-profiler"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_profile_step_latencies() -> None:
    prof = mod.profile_step_latencies(_sample_durations())
    assert prof["step_count"] == 3
    assert prof["slowest_step"] == "fetch"
    assert prof["steps"][0]["tail_ratio"] > 3.0


def test_find_stragglers() -> None:
    res = mod.find_stragglers(_sample_durations(), tail_ratio_threshold=2.5, step_sla_ms={"persist": 55})
    names = {s["step"] for s in res["stragglers"]}
    assert names == {"fetch", "persist"}


def test_analyze_amdahl_bounds() -> None:
    steps = [
        {"id": "init", "duration_ms": 200, "parallelizable": False},
        {"id": "work", "duration_ms": 800, "parallelizable": True},
    ]
    res = mod.analyze_amdahl_bounds(steps, worker_counts=[1, 2, 4])
    assert res["serial_fraction"] == 0.2
    assert res["theoretical_max_speedup"] == 5.0
    assert res["projections"][2]["speedup"] == 2.5


def test_check_workflow_sla() -> None:
    ok = mod.check_workflow_sla([100, 120, 130, 140, 150], {"p95": 200, "p99": 250})
    assert ok["compliant"] is True

    bad = mod.check_workflow_sla([100, 120, 130, 140, 400], {"p95": 200})
    assert bad["compliant"] is False
    assert bad["breaches"][0]["metric"] == "p95"


def test_compare_profiles() -> None:
    base = {"a": [100, 100, 100], "b": [200, 200, 200]}
    cand = {"a": [150, 150, 150], "b": [120, 120, 120]}
    cmp_res = mod.compare_profiles(base, cand, regression_pct_threshold=10.0)
    assert cmp_res["regressed_steps"] == ["a"]
    assert cmp_res["improved_steps"] == ["b"]
    assert cmp_res["has_regressions"] is True


def test_invalid_durations_rejected() -> None:
    assert mod.handle_tool("profile_step_latencies", {"step_durations": {"a": []}})["ok"] is False
    assert mod.handle_tool("profile_step_latencies", {"step_durations": {"a": [-1]}})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"step_durations": _sample_durations()})
    assert mod.main(["--tool", "profile_step_latencies", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "profile_step_latencies", "--args", "{bad"]) == 2
