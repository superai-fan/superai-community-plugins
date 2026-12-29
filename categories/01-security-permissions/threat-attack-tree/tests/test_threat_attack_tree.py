"""Tests for threat-attack-tree plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

SAMPLE_TREE = {
    "id": "root",
    "title": "Database Breach",
    "gate": "OR",
    "children": [
        {
            "id": "path_cred",
            "title": "Credential Compromise",
            "gate": "AND",
            "children": [
                {"id": "phish", "title": "Phish Operator", "probability": 0.4, "cost": 100},
                {"id": "bypass_mfa", "title": "Bypass MFA", "probability": 0.25, "cost": 400},
            ],
        },
        {"id": "sqli", "title": "SQL Injection", "probability": 0.2, "cost": 250},
    ],
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-threat-attack-tree"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/threat-attack-tree"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_attack_tree_probability_and_cost():
    res = handle_tool("evaluate_attack_tree", {"tree": SAMPLE_TREE, "impact_value": 100000})
    assert res["ok"] is True
    d = res["result"]
    # AND branch = 0.4 * 0.25 = 0.1; OR with 0.2 = 1 - 0.9 * 0.8 = 0.28
    assert d["root_probability"] == 0.28
    assert d["expected_loss"] == 28000.0
    assert d["min_attacker_cost"] == 250.0


def test_evaluate_attack_tree_with_blocked_leaves():
    res = handle_tool("evaluate_attack_tree", {"tree": SAMPLE_TREE, "blocked_leaves": ["sqli", "bypass_mfa"]})
    assert res["ok"] is True
    assert res["result"]["root_probability"] == 0.0
    assert res["result"]["feasible"] is False


def test_find_min_cut_sets():
    res = handle_tool("find_min_cut_sets", {"tree": SAMPLE_TREE})
    assert res["ok"] is True
    d = res["result"]
    assert d["cut_set_count"] == 2
    assert d["single_point_of_failure_leaves"] == ["sqli"]
    assert ["bypass_mfa", "phish"] in d["cut_sets"]


def test_rank_mitigation_roi():
    controls = [
        {"id": "c_waf", "name": "Parameterized Queries", "cost": 2000, "blocks": ["sqli"]},
        {"id": "c_fido", "name": "Phishing-Resistant MFA", "cost": 5000, "blocks": ["bypass_mfa"]},
    ]
    res = handle_tool("rank_mitigation_roi", {"tree": SAMPLE_TREE, "controls": controls, "impact_value": 100000})
    assert res["ok"] is True
    ranking = res["result"]["ranking"]
    assert ranking[0]["id"] == "c_waf"
    # Root drops from 0.28 to 0.10 (path_cred only) => delta 0.18 => 18000 saved.
    assert ranking[0]["loss_saved"] == 18000.0
    assert ranking[0]["roi_ratio"] == 9.0


def test_plan_budgeted_defense():
    controls = [
        {"id": "c_waf", "name": "Parameterized Queries", "cost": 2000, "blocks": ["sqli"]},
        {"id": "c_fido", "name": "FIDO2 MFA", "cost": 5000, "blocks": ["bypass_mfa"]},
        {"id": "c_train", "name": "Phishing Training", "cost": 1500, "blocks": ["phish"]},
    ]
    res = handle_tool("plan_budgeted_defense", {"tree": SAMPLE_TREE, "controls": controls, "budget": 4000, "impact_value": 100000})
    assert res["ok"] is True
    d = res["result"]
    assert d["residual_probability"] == 0.0
    assert d["spent"] <= 4000


def test_render_tree_markdown():
    res = handle_tool("render_tree_markdown", {"tree": SAMPLE_TREE, "blocked_leaves": ["sqli"]})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "[OR]" in md and "[AND]" in md and "[BLOCKED]" in md


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("evaluate_attack_tree", {"tree": {"id": "x", "probability": 1.5}})["ok"] is False
    assert handle_tool("plan_budgeted_defense", {"tree": SAMPLE_TREE, "controls": [], "budget": -1})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "find_min_cut_sets", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "find_min_cut_sets", "--args", json.dumps({"tree": SAMPLE_TREE})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["cut_set_count"] == 2
