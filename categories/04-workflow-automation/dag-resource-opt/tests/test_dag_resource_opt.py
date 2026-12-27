"""Tests for superai-dag-resource-opt."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dag_resource_opt as mod  # noqa: E402


def _tasks() -> list[dict]:
    return [
        {"id": "train_a", "duration": 6, "requires": {"gpu": 1}},
        {"id": "train_b", "duration": 5, "requires": {"gpu": 1}},
        {"id": "prep", "duration": 3, "requires": {"cpu": 1}},
        {"id": "eval", "duration": 2, "deps": ["train_a", "train_b", "prep"], "requires": {"cpu": 1}},
    ]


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
    assert manifest["id"] == "superai-dag-resource-opt"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_schedule_rcpsp_respects_exclusive_gpu() -> None:
    res = mod.handle_tool("schedule_rcpsp", {"tasks": _tasks(), "capacities": {"gpu": 1, "cpu": 2}})
    assert res["ok"] is True
    assert res["result"]["makespan"] == 13


def test_compare_priority_rules() -> None:
    res = mod.handle_tool("compare_priority_rules", {"tasks": _tasks(), "capacities": {"gpu": 1, "cpu": 2}})
    assert res["ok"] is True
    assert len(res["result"]["comparison"]) == 3
    assert res["result"]["best_makespan"] == 13


def test_analyze_pool_utilization_bottleneck() -> None:
    res = mod.handle_tool("analyze_pool_utilization", {"tasks": _tasks(), "capacities": {"gpu": 1, "cpu": 2}})
    assert res["ok"] is True
    assert res["result"]["bottleneck_pool"] == "gpu"
    assert res["result"]["pools"]["gpu"]["peak_used"] == 1


def test_suggest_capacity_upgrade_picks_gpu() -> None:
    res = mod.handle_tool("suggest_capacity_upgrade", {"tasks": _tasks(), "capacities": {"gpu": 1, "cpu": 2}})
    assert res["ok"] is True
    assert res["result"]["recommended_pool"] == "gpu"
    assert res["result"]["options"][0]["time_saved"] == 5


def test_audit_resource_plan() -> None:
    res = mod.handle_tool("audit_resource_plan", {"tasks": _tasks(), "capacities": {"gpu": 1, "cpu": 2}})
    assert res["ok"] is True
    assert res["result"]["bottleneck_pool"] == "gpu"
    assert res["result"]["finding_count"] >= 1


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("schedule_rcpsp", {"tasks": [{"id": "a", "duration": 2, "requires": {"gpu": 3}}], "capacities": {"gpu": 1}})["ok"] is False
    cyclic = [{"id": "a", "deps": ["b"]}, {"id": "b", "deps": ["a"]}]
    assert mod.handle_tool("schedule_rcpsp", {"tasks": cyclic, "capacities": {"gpu": 1}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-dag-resource-opt"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"tasks": _tasks(), "capacities": {"gpu": 1, "cpu": 2}})
    assert mod.main(["--tool", "schedule_rcpsp", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "schedule_rcpsp", "--args", "{bad"]) == 2
