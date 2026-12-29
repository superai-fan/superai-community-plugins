"""Tests for superai-tender-bid-skill."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import tender_bid_skill as mod  # noqa: E402


def test_extract_requirements_categories() -> None:
    rfp = (
        "1. ★ Bidders must submit ISO 27001 certification.\n"
        "2. Maximum budget ceiling is 500000 RMB.\n"
        "3. Delivery deadline is 2026-09-30.\n"
        "4. Technical architecture evaluation accounts for 40 points.\n"
        "5. Provide three local reference case studies.\n"
    )
    res = mod.extract_requirements(rfp)
    assert res["total"] == 5
    assert res["mandatory_count"] == 1
    cats = [r["category"] for r in res["requirements"]]
    assert cats[0] == "mandatory"
    assert "budget" in cats
    assert "timeline" in cats
    assert "scored" in cats


def test_build_scoring_matrix_balanced_and_unbalanced() -> None:
    balanced = mod.build_scoring_matrix(
        [
            {"name": "Technical Solution", "weight": 50},
            {"name": "Commercial Price", "weight": 30},
            {"name": "Delivery SLA", "weight": 20},
        ]
    )
    assert balanced["weights_balanced"] is True
    assert balanced["total_weight"] == 100.0
    assert balanced["matrix"][0]["name"] == "Technical Solution"
    assert balanced["matrix"][0]["priority"] == "high"

    unbalanced = mod.build_scoring_matrix([{"name": "Only Tech", "weight": 80}])
    assert unbalanced["weights_balanced"] is False
    assert len(unbalanced["warnings"]) == 1


def test_draft_bid_outline_en_and_zh() -> None:
    reqs = mod.extract_requirements("★ 必须具备三级等保资质。\n评分权重 40 分。")["requirements"]
    out_zh = mod.draft_bid_outline("智慧政务云项目", reqs, language="zh")
    assert out_zh["section_count"] == 5
    assert "REQ-001" in out_zh["markdown"]

    out_en = mod.draft_bid_outline("Smart Grid RFP", reqs, language="en")
    assert out_en["markdown"].startswith("# Smart Grid RFP")


def test_check_responsiveness_risk_and_ready() -> None:
    reqs = [
        {"id": "REQ-001", "mandatory": True, "text": "ISO 27001 certification required", "keywords": ["ISO", "27001", "certification"]},
        {"id": "REQ-002", "mandatory": False, "text": "24x7 support SLA", "keywords": ["support", "SLA"]},
    ]
    bad = mod.check_responsiveness(reqs, "We offer basic email help during weekdays.")
    assert bad["verdict"] == "DISQUALIFICATION_RISK"
    assert bad["mandatory_risks"] == ["REQ-001"]

    good = mod.check_responsiveness(reqs, "Enclosed ISO 27001 certification copy and full 24x7 support SLA details.")
    assert good["verdict"] == "READY"
    assert good["coverage_pct"] == 100.0


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("extract_requirements", {"text": "  "})["ok"] is False
    assert mod.handle_tool("build_scoring_matrix", {"criteria": []})["ok"] is False
    assert mod.handle_tool("draft_bid_outline", {"project_title": "X", "language": "fr"})["ok"] is False
    assert mod.handle_tool("check_responsiveness", {"requirements": [], "response_text": "hi"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-tender-bid-skill"
    assert len(listed["tools"]) == 4

    rc = mod.main([
        "--tool",
        "build_scoring_matrix",
        "--args",
        json.dumps({"criteria": [{"name": "Tech", "weight": 60}, {"name": "Price", "weight": 40}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["weights_balanced"] is True


def test_manifest_and_skill_md_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tender-bid-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert set(manifest["compat"]) == {"superai", "mcp", "skill_md", "dsh"}

    skill_text = (PLUGIN_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: tender-bid-skill" in skill_text
    assert "description:" in skill_text
