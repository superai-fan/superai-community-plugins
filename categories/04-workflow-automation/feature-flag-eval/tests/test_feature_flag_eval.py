"""Tests for feature-flag-eval plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import feature_flag_eval as mod


def _sample_flags() -> dict:
    return {
        "parent_ui": {"enabled": True, "rollout_pct": 100, "owner": "ui-team", "expires_at": "2026-12-31"},
        "new_checkout": {
            "enabled": True,
            "requires": ["parent_ui"],
            "rollout_pct": 30,
            "owner": "pay-team",
            "rules": [
                {"id": "beta", "when": {"plan": {"in": ["pro", "ent"]}, "region": "us"}, "rollout_pct": 100, "serve": "v2"},
            ],
            "variants": [{"name": "v2", "weight": 50}, {"name": "v3", "weight": 50}],
        },
        "exp_a": {"enabled": True, "rollout_pct": 100, "mutex_group": {"name": "home", "start_pct": 0, "end_pct": 50}, "owner": "g1"},
        "exp_b": {"enabled": True, "rollout_pct": 100, "mutex_group": {"name": "home", "start_pct": 50, "end_pct": 100}, "owner": "g2"},
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-feature-flag-eval"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_flag_targeting_and_determinism() -> None:
    flags = _sample_flags()
    ctx = {"user_id": "u-42", "plan": "pro", "region": "us"}
    a = mod.evaluate_flag(flags, "new_checkout", ctx)
    b = mod.evaluate_flag(flags, "new_checkout", ctx)
    assert a == b
    assert a["enabled"] is True
    assert a["served"] == "v2"
    assert a["reason"] == "matched_rule:beta"


def test_evaluate_flag_prerequisite_and_kill_switch() -> None:
    flags = _sample_flags()
    flags["parent_ui"]["kill_switch"] = True
    res = mod.evaluate_flag(flags, "new_checkout", {"user_id": "u-42", "plan": "pro", "region": "us"})
    assert res["enabled"] is False
    assert res["reason"] == "prerequisite_off:parent_ui"


def test_mutex_groups_are_exclusive() -> None:
    flags = _sample_flags()
    both_on = 0
    for i in range(100):
        ctx = {"user_id": f"user_{i}"}
        a = mod.evaluate_flag(flags, "exp_a", ctx)["enabled"]
        b = mod.evaluate_flag(flags, "exp_b", ctx)["enabled"]
        assert a != b
        if a and b:
            both_on += 1
    assert both_on == 0


def test_evaluate_batch_summary() -> None:
    ctxs = [{"user_id": f"u-{i}", "plan": "free"} for i in range(50)]
    out = mod.evaluate_batch(_sample_flags(), ctxs, flag_keys=["parent_ui", "new_checkout"])
    assert out["summary"]["parent_ui"]["enabled_rate"] == 1.0
    assert out["context_count"] == 50


def test_check_bucketing_distribution_uniformity() -> None:
    dist = mod.check_bucketing_distribution("search_v2", rollout_pct=25.0, sample_size=1000)
    assert dist["balanced"] is True
    assert 18.0 <= dist["actual_pct"] <= 32.0


def test_audit_rollout_safety_detects_cycles_and_overlap() -> None:
    bad = {
        "a": {"enabled": True, "requires": ["b"], "mutex_group": {"name": "m", "start_pct": 0, "end_pct": 60}},
        "b": {"enabled": True, "requires": ["a"], "mutex_group": {"name": "m", "start_pct": 40, "end_pct": 90}},
    }
    rep = mod.audit_rollout_safety(bad)
    assert rep["verdict"] == "fail"
    codes = {f["code"] for f in rep["findings"]}
    assert {"cyclic_prerequisite", "mutex_overlap"}.issubset(codes)

    clean = mod.audit_rollout_safety(_sample_flags())
    assert clean["verdict"] == "pass"


def test_diff_flag_configs() -> None:
    base = {"f1": {"enabled": True, "rollout_pct": 10}, "old": {"enabled": False}}
    cand = {"f1": {"enabled": True, "rollout_pct": 50}, "new": {"enabled": True, "rollout_pct": 5}}
    diff = mod.diff_flag_configs(base, cand)
    assert diff["added"] == ["new"]
    assert diff["removed"] == ["old"]
    assert diff["changed"][0]["rollout_pct_delta"] == 40.0


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_flag", {"flags": {}, "flag_key": "missing", "context": {}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"flag_key": "k", "rollout_pct": 50, "sample_size": 100})
    assert mod.main(["--tool", "check_bucketing_distribution", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "check_bucketing_distribution", "--args", "{bad"]) == 2
