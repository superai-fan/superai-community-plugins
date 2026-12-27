"""Tests for chaos-fault-sched plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chaos_fault_sched as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chaos-fault-sched"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_fault_schedule_deterministic_and_blackout() -> None:
    a = mod.generate_fault_schedule(["api", "db"], horizon_sec=3600, window_count=4, seed=7)
    b = mod.generate_fault_schedule(["api", "db"], horizon_sec=3600, window_count=4, seed=7)
    assert a["windows"] == b["windows"]
    assert a["window_count"] == 4

    bw = mod.generate_fault_schedule(["api"], horizon_sec=1000, window_count=2, blackouts=[{"start_sec": 0, "end_sec": 1000}])
    assert bw["skipped_for_blackout"] == 2


def test_verify_abort_triggers() -> None:
    ok = mod.generate_fault_schedule(["api"], window_count=2)["windows"]
    assert mod.verify_abort_triggers(ok)["valid"] is True

    bad = [{"id": "f1", "start_sec": 0, "end_sec": 900, "duration_sec": 900}]
    res = mod.verify_abort_triggers(bad, max_window_sec=600)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"missing_abort_trigger", "excessive_duration"}.issubset(codes)


def test_compute_coverage_score() -> None:
    wins = mod.generate_fault_schedule(["api", "db", "cache"], window_count=2)["windows"]
    cov = mod.compute_coverage_score(wins, ["api", "db", "cache"])
    assert cov["uncovered_targets"] == ["cache"]
    assert cov["coverage_score"] < 100.0


def test_detect_fault_collisions() -> None:
    wins = [
        {"id": "w1", "start_sec": 0, "end_sec": 100, "blast_pct": 15},
        {"id": "w2", "start_sec": 50, "end_sec": 150, "blast_pct": 20},
    ]
    col = mod.detect_fault_collisions(wins, max_concurrent_faults=1, max_combined_blast_pct=25)
    assert col["has_collisions"] is True
    assert col["peak_concurrent"] == 2
    assert col["peak_combined_blast_pct"] == 35.0


def test_audit_chaos_plan() -> None:
    wins = mod.generate_fault_schedule(["api", "db", "queue", "auth"], window_count=4)["windows"]
    aud = mod.audit_chaos_plan(wins, ["api", "db", "queue", "auth"])
    assert aud["verdict"] == "pass"


def test_invalid_inputs_rejected() -> None:
    assert mod.handle_tool("generate_fault_schedule", {"targets": []})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"targets": ["api", "db"], "window_count": 2, "seed": 1})
    assert mod.main(["--tool", "generate_fault_schedule", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "generate_fault_schedule", "--args", "{bad"]) == 2
