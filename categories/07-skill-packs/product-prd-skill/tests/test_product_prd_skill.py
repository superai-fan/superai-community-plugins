"""Tests for superai-product-prd-skill."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import product_prd_skill as mod  # noqa: E402


def test_draft_prd_en_and_zh() -> None:
    en = mod.draft_prd(
        title="Team Quota Alerts",
        problem="Admins discover quota exhaustion only after jobs fail.",
        goals=["Reduce unexpected quota outages by 60%."],
        non_goals=["Automated billing upgrades in v1."],
        user_stories=["As an admin, I want email warnings at 80% usage."],
        risks=["Alert fatigue if thresholds are too noisy."],
        language="en",
    )
    assert len(en["acceptance_criteria"]) == 1
    assert en["acceptance_criteria"][0]["id"] == "AC-01"
    assert "## 5. Acceptance Criteria" in en["markdown"]

    zh = mod.draft_prd(
        title="用量预警通知",
        problem="管理员往往在任务失败后才发现额度耗尽。",
        language="zh",
    )
    assert "# PRD：用量预警通知" in zh["markdown"]
    assert zh["user_stories"][0]["id"] == "US-01"


def test_prioritize_rice_ranking_and_flags() -> None:
    res = mod.prioritize_rice([
        {"name": "Low Priority", "reach": 100, "impact": 0.5, "confidence": 0.5, "effort": 2},
        {"name": "Top Initiative", "reach": 1000, "impact": 3, "confidence": 0.8, "effort": 3},
        {"name": "Solid Win", "reach": 400, "impact": 2, "confidence": 0.75, "effort": 2},
    ])
    ranked = res["ranked"]
    assert ranked[0]["name"] == "Top Initiative"
    assert ranked[0]["rice_score"] == 800.0
    assert ranked[0]["tier"] == "P0"
    assert ranked[1]["tier"] == "P1"
    assert ranked[2]["low_confidence_flag"] is True
    assert ranked[2]["tier"] == "Backlog"


def test_generate_edge_cases_base_and_traits() -> None:
    base = mod.generate_edge_cases("User Directory")
    assert base["category_count"] == 3
    assert base["total_checks"] >= 8

    rich = mod.generate_edge_cases("Global Checkout", traits=["auth", "payment", "i18n"])
    assert rich["category_count"] == 6
    assert "payment" in rich["checklist"]
    assert len(rich["checklist"]["payment"]) == 3


def test_handle_tool_errors_and_bounds() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("draft_prd", {"title": "X", "problem": " "})["ok"] is False
    assert mod.handle_tool("prioritize_rice", {"items": []})["ok"] is False
    assert mod.handle_tool(
        "prioritize_rice",
        {"items": [{"name": "Bad", "reach": 10, "impact": 1, "confidence": 1.5, "effort": 1}]},
    )["ok"] is False
    assert mod.handle_tool(
        "prioritize_rice",
        {"items": [{"name": "ZeroEffort", "reach": 10, "impact": 1, "confidence": 0.8, "effort": 0}]},
    )["ok"] is False
    assert mod.handle_tool("generate_edge_cases", {"feature_name": "X", "traits": ["unknown"]})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-product-prd-skill"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "generate_edge_cases",
        "--args",
        json.dumps({"feature_name": "File Import", "traits": ["upload", "batch"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "upload" in out["result"]["checklist"]


def test_manifest_and_skill_md_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-product-prd-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert set(manifest["compat"]) == {"superai", "mcp", "skill_md", "dsh"}

    skill_text = (PLUGIN_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: product-prd-skill" in skill_text
    assert "description:" in skill_text
