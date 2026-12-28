"""Tests for nist-csf-mapper plugin."""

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


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-nist-csf-mapper"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/nist-csf-mapper"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_subcategories():
    res = handle_tool("list_subcategories", {"function": "govern"})
    assert res["ok"] is True
    assert res["result"]["count"] == 3


def test_assess_maturity_evidence_downgrade():
    res = handle_tool(
        "assess_maturity",
        {
            "assessments": [
                {"id": "GV.OC-01", "tier": 4, "evidence": ["ev-1"]},
                {"id": "PR.AA-01", "tier": 4, "evidence": []},
            ]
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["downgraded_count"] == 1
    smap = {s["id"]: s for s in d["subcategories"]}
    assert smap["GV.OC-01"]["effective_tier"] == 4
    assert smap["PR.AA-01"]["effective_tier"] == 1


def test_generate_gap_roadmap():
    res = handle_tool(
        "generate_gap_roadmap",
        {"assessments": [{"id": "GV.OC-01", "tier": 3, "evidence": ["e1"]}], "target_tier": 3},
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["gap_count"] == 14
    assert all(g["id"] != "GV.OC-01" for g in d["roadmap"])


def test_compare_profiles():
    prev = [{"id": "GV.OC-01", "tier": 2, "evidence": ["e1"]}, {"id": "PR.AA-01", "tier": 3, "evidence": ["e2"]}]
    curr = [{"id": "GV.OC-01", "tier": 3, "evidence": ["e1"]}, {"id": "PR.AA-01", "tier": 2, "evidence": ["e2"]}]
    res = handle_tool("compare_profiles", {"previous": prev, "current": curr})
    assert res["ok"] is True
    assert res["result"]["status"] == "regressed"
    assert len(res["result"]["improved"]) == 1
    assert len(res["result"]["regressed"]) == 1


def test_render_profile_markdown():
    res = handle_tool("render_profile_markdown", {"assessments": [{"id": "DE.CM-01", "tier": 3, "evidence": ["e1"]}]})
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "| Function | Avg Tier |" in md
    assert "Govern" in md and "Recover" in md


def test_full_tier_four_assessment():
    all_ids = [s["id"] for s in handle_tool("list_subcategories", {})["result"]["subcategories"]]
    full = [{"id": sid, "tier": 4, "evidence": ["ev-ok"]} for sid in all_ids]
    res = handle_tool("assess_maturity", {"assessments": full})
    assert res["result"]["overall_tier"] == 4.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_subcategories", {"function": "bogus"})["ok"] is False
    assert handle_tool("assess_maturity", {"assessments": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_subcategories", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_subcategories", "--args", '{"function":"recover"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 2
