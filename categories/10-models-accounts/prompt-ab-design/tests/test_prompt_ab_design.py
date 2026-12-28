"""Tests for superai-prompt-ab-design."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-prompt-ab-design"
    assert manifest["slug"] == "prompt-ab-design"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-ab-design"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_estimate_sample_size_proportion_and_paired() -> None:
    unpaired = handle_tool(
        "estimate_sample_size",
        {"metric_type": "proportion", "baseline_rate": 0.70, "mde": 0.05, "power": 0.8},
    )
    assert unpaired["ok"] is True
    assert unpaired["result"]["required_per_arm"] > 1000

    paired = handle_tool(
        "estimate_sample_size",
        {"metric_type": "proportion", "baseline_rate": 0.70, "mde": 0.05, "power": 0.8, "paired": True, "correlation": 0.5},
    )
    assert paired["ok"] is True
    assert paired["result"]["required_per_arm"] < unpaired["result"]["required_per_arm"]


def test_calc_mde_continuous_shrinks_with_n() -> None:
    small = handle_tool("calc_mde", {"sample_size": 100, "metric_type": "continuous", "std_dev": 1.0})
    large = handle_tool("calc_mde", {"sample_size": 400, "metric_type": "continuous", "std_dev": 1.0})
    assert small["ok"] is True and large["ok"] is True
    assert abs(large["result"]["mde_absolute"] - small["result"]["mde_absolute"] / 2.0) < 0.01


def test_adjust_multiple_hypotheses_methods() -> None:
    pvals = [0.005, 0.02, 0.03, 0.20]
    bonf = handle_tool("adjust_multiple_hypotheses", {"p_values": pvals, "method": "bonferroni"})
    holm = handle_tool("adjust_multiple_hypotheses", {"p_values": pvals, "method": "holm"})
    fdr = handle_tool("adjust_multiple_hypotheses", {"p_values": pvals, "method": "bh_fdr"})
    assert bonf["ok"] is True and holm["ok"] is True and fdr["ok"] is True
    assert bonf["result"]["adjusted_p_values"][0] == 0.02
    assert fdr["result"]["significant_count"] >= holm["result"]["significant_count"] >= bonf["result"]["significant_count"]


def test_plan_sequential_bounds_obrien_fleming() -> None:
    res = handle_tool(
        "plan_sequential_bounds",
        {"num_looks": 4, "alpha": 0.05, "spending": "obrien_fleming", "total_samples": 1000},
    )
    assert res["ok"] is True
    bounds = res["result"]["bounds"]
    assert len(bounds) == 4
    assert bounds[0]["z_critical_two_sided"] > bounds[-1]["z_critical_two_sided"]
    assert bounds[-1]["cumulative_samples"] == 1000


def test_pocock_bounds() -> None:
    res = handle_tool("plan_sequential_bounds", {"num_looks": 3, "alpha": 0.05, "spending": "pocock"})
    assert res["ok"] is True
    assert abs(res["result"]["bounds"][-1]["cumulative_alpha"] - 0.05) < 0.001


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("estimate_sample_size", {"mde": 0})["ok"] is False
    assert handle_tool("calc_mde", {"sample_size": 1})["ok"] is False
    assert handle_tool("adjust_multiple_hypotheses", {"p_values": [1.5]})["ok"] is False
    assert handle_tool("plan_sequential_bounds", {"num_looks": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "calc_mde", "--args", json.dumps({"sample_size": 250, "baseline_rate": 0.5})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["mde_absolute"] > 0
    assert main(["--tool", "calc_mde", "--args", "{bad"]) == 1
