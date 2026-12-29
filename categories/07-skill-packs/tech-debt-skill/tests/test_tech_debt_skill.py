"""Tests for tech-debt-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tech_debt_skill as mod

EXPECTED_MANIFEST_KEYS = {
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


def _items() -> list[dict]:
    return [
        {
            "id": "TD-1",
            "title": "Split billing batch job",
            "module": "billing",
            "risk": "high",
            "business_value": 9,
            "time_criticality": 8,
            "risk_reduction": 9,
            "impact": 9,
            "confidence": 8,
            "ease": 7,
            "effort_days": 2,
            "monthly_interest_hours": 16,
            "owner": "@billing-team",
            "acceptance_criteria": "Batch p95 < 5m",
        },
        {
            "id": "TD-2",
            "title": "Refactor legacy CSV export",
            "module": "reporting",
            "risk": "medium",
            "business_value": 5,
            "time_criticality": 4,
            "risk_reduction": 5,
            "impact": 6,
            "confidence": 7,
            "ease": 5,
            "effort_days": 5,
            "monthly_interest_hours": 4,
            "owner": "@data-team",
            "acceptance_criteria": "Zero OOM on 1M rows",
        },
    ]


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tech-debt-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: tech-debt-skill" in skill
    assert "WSJF" in skill and "ICE" in skill


def test_score_debt_items_all_methods() -> None:
    for method in ("wsjf", "ice", "interest"):
        res = mod.score_debt_items(_items(), method=method)
        assert res["ranked"][0]["id"] == "TD-1"


def test_group_by_module_hotspots() -> None:
    res = mod.group_by_module(_items())
    assert res["module_count"] == 2
    assert res["hotspots"][0]["module"] == "billing"
    assert res["hotspots"][0]["high_risk_count"] == 1


def test_plan_sprint_paydown_respects_budget() -> None:
    plan = mod.plan_sprint_paydown(_items(), capacity_days=4, method="wsjf")
    assert plan["selected_ids"] == ["TD-1"]
    assert plan["used_days"] == 2.0
    assert len(plan["deferred"]) == 1
    assert plan["retired_monthly_interest_hours"] == 16.0


def test_audit_debt_register_clean_and_incomplete() -> None:
    clean = mod.audit_debt_register(_items())
    assert clean["clean"] is True
    assert clean["hygiene_score"] == 100

    dirty = mod.audit_debt_register([{"id": "TD-9", "title": "Vague"}])
    assert dirty["clean"] is False
    assert dirty["issue_count"] == 4


def test_render_quarterly_report_envelope() -> None:
    out = mod.handle_tool("render_quarterly_report", {"quarter": "2027-Q2", "items": _items(), "capacity_days": 5})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_quarterly_report"
    assert "# Quarterly Technical Debt Report: 2027-Q2" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("score_debt_items", {"items": []})["ok"] is False
    assert mod.handle_tool("score_debt_items", {"items": _items(), "method": "gut"})["ok"] is False
    assert mod.handle_tool("plan_sprint_paydown", {"items": _items(), "capacity_days": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "group_by_module", "--args", json.dumps({"items": _items()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["module_count"] == 2
