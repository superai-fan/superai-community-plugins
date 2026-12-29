"""Tests for threat-mitre-map plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import threat_mitre_map as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-threat-mitre-map"
    assert manifest["slug"] == "threat-mitre-map"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_map_coverage_defense_in_depth() -> None:
    controls = [
        {"id": "waf", "layer": "prevent", "techniques": ["T1190"]},
        {"id": "siem", "layer": "detect", "techniques": ["T1190", "T1078"]},
        {"id": "unknown", "layer": "audit", "techniques": ["T9999"]},
    ]
    res = mod.map_coverage(controls)
    assert res["covered_techniques"] == 2
    assert res["unknown_technique_ids"] == ["T9999"]
    t1190 = next(t for t in res["techniques"] if t["id"] == "T1190")
    assert t1190["status"] == "defense_in_depth"
    t1078 = next(t for t in res["techniques"] if t["id"] == "T1078")
    assert t1078["status"] == "single_layer"


def test_find_blind_spots() -> None:
    spots = mod.find_blind_spots([{"id": "mfa", "layer": "prevent", "techniques": ["T1078"]}])
    assert spots["uncovered_count"] == 17
    assert spots["single_layer_count"] == 1
    assert "Exfiltration" in spots["empty_tactics"]


def test_prioritize_gaps_with_focus() -> None:
    res = mod.prioritize_gaps([], focus_tactics=["Exfiltration"], top_n=3)
    assert len(res["top_gaps"]) == 3
    assert res["top_gaps"][0]["id"] == "T1041"


def test_compare_coverage() -> None:
    before = [{"id": "c1", "layer": "detect", "techniques": ["T1078"]}]
    after = [
        {"id": "c1", "layer": "detect", "techniques": ["T1078", "T1190"]},
        {"id": "c2", "layer": "prevent", "techniques": ["T1486"]},
    ]
    cmp_res = mod.compare_coverage(before, after)
    assert cmp_res["improved"] is True
    assert set(cmp_res["newly_covered"]) == {"T1190", "T1486"}
    assert cmp_res["regressed"] == []


def test_render_coverage_markdown() -> None:
    out = mod.handle_tool("render_coverage_markdown", {
        "title": "Q1 Posture",
        "controls": [{"id": "bk", "layer": "prevent", "techniques": ["T1486"]}],
    })
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "# Q1 Posture" in out["result"]["markdown"]
    assert "## Tactic Breakdown" in out["result"]["markdown"]


def test_zero_controls_score() -> None:
    res = mod.map_coverage([])
    assert res["overall_coverage_pct"] == 0.0
    assert res["weighted_coverage_pct"] == 0.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("prioritize_gaps", {"controls": [], "top_n": 0})["ok"] is False
    assert mod.handle_tool("map_coverage", {"controls": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"controls": [{"id": "c1", "layer": "prevent", "techniques": ["T1078"]}]})
    assert mod.main(["--tool", "map_coverage", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["covered_techniques"] == 1
    assert mod.main(["--tool", "map_coverage", "--args", "{bad"]) == 2
