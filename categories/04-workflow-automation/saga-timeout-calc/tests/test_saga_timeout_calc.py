"""Tests for superai-saga-timeout-calc."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saga_timeout_calc as mod  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-saga-timeout-calc"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"].startswith("https://superai.fan/plugins/")
    assert manifest["homepage"].endswith(manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_propagate_deadlines_valid_and_violation() -> None:
    good_tree = {
        "name": "gateway",
        "mode": "sequential",
        "children": [
            {"name": "auth", "timeout_ms": 100, "estimated_ms": 40},
            {"name": "order", "timeout_ms": 200, "estimated_ms": 90},
        ],
    }
    res = mod.handle_tool("propagate_deadlines", {"root_budget_ms": 500, "overhead_ms": 10, "tree": good_tree})
    assert res["ok"] is True
    assert res["result"]["valid"] is True

    bad_tree = {
        "name": "gateway",
        "mode": "parallel",
        "children": [{"name": "slow_db", "timeout_ms": 800, "estimated_ms": 200}],
    }
    bad = mod.handle_tool("propagate_deadlines", {"root_budget_ms": 500, "overhead_ms": 10, "tree": bad_tree})
    assert bad["ok"] is True
    assert bad["result"]["valid"] is False
    assert bad["result"]["violations"][0]["issue"] == "child_exceeds_parent"


def test_calc_retry_amplification_storm() -> None:
    res = mod.handle_tool(
        "calc_retry_amplification",
        {
            "base_rps": 100,
            "hops": [
                {"service": "edge", "max_attempts": 3, "failure_prob": 0.1},
                {"service": "api", "max_attempts": 3, "failure_prob": 0.1},
                {"service": "db", "max_attempts": 2, "failure_prob": 0.1},
            ],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["worst_case_factor"] == 18.0
    assert data["risk_level"] == "critical"
    assert data["expected_factor"] < data["worst_case_factor"]


def test_recommend_hedge_cutoff() -> None:
    res = mod.handle_tool(
        "recommend_hedge_cutoff",
        {"p50_ms": 20, "p95_ms": 90, "p99_ms": 180, "max_extra_load_pct": 3.0},
    )
    assert res["ok"] is True
    data = res["result"]
    assert 90.0 <= data["recommended_cutoff_ms"] <= 180.0
    assert data["hedging_beneficial"] is True


def test_analyze_fanout_risk_quorum_helps() -> None:
    res = mod.handle_tool(
        "analyze_fanout_risk",
        {"fanout": 20, "per_call_timeout_prob": 0.02, "required_quorum": 18},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["quorum_fail_prob"] < data["all_must_succeed_fail_prob"]
    assert abs(data["quorum_fail_prob"] + data["quorum_success_prob"] - 1.0) < 1e-5


def test_audit_timeout_tree_grades() -> None:
    good = mod.handle_tool(
        "audit_timeout_tree",
        {
            "root_budget_ms": 500,
            "tree": {"name": "gw", "timeout_ms": 480, "max_attempts": 2, "jitter": True, "children": [{"name": "svc", "timeout_ms": 200, "max_attempts": 2, "jitter": True}]},
        },
    )
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"

    bad = mod.handle_tool(
        "audit_timeout_tree",
        {
            "root_budget_ms": 300,
            "tree": {"name": "gw", "max_attempts": 3, "children": [{"name": "svc", "timeout_ms": 500, "max_attempts": 4}]},
        },
    )
    assert bad["ok"] is True
    assert bad["result"]["grade"] == "fail"
    assert bad["result"]["max_amplification"] == 12


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("propagate_deadlines", {"root_budget_ms": -1, "tree": {}})["ok"] is False
    assert mod.handle_tool("recommend_hedge_cutoff", {"p50_ms": 100, "p95_ms": 50, "p99_ms": 200})["ok"] is False
    assert mod.handle_tool("analyze_fanout_risk", {"fanout": 5, "per_call_timeout_prob": 0.1, "required_quorum": 6})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-saga-timeout-calc"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"fanout": 10, "per_call_timeout_prob": 0.01})
    assert mod.main(["--tool", "analyze_fanout_risk", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "analyze_fanout_risk", "--args", "bad-json"]) == 2
