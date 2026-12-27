"""Tests for cloud-finops-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cloud_finops_skill as mod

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


def _sample_resources() -> list[dict]:
    return [
        {"id": "web-01", "type": "compute", "monthly_cost": 400, "avg_cpu_pct": 12, "egress_pct_of_cost": 30, "tags": {"owner": "@web", "service": "web", "cost_center": "eng"}},
        {"id": "vol-9", "type": "storage", "monthly_cost": 100, "idle": True, "tags": {"owner": "@web"}},
        {"id": "obj-1", "type": "storage", "monthly_cost": 200, "storage_tier": "hot", "cold_days": 90, "tags": {}},
    ]


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cloud-finops-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: cloud-finops-skill" in skill
    assert "rightsizing" in skill.lower() and "tagging" in skill.lower()


def test_audit_finops_resources() -> None:
    res = mod.audit_finops_resources(_sample_resources())
    assert res["total_monthly_spend"] == 700.0
    assert res["total_estimated_monthly_savings"] > 300.0
    levers = {f["lever"] for f in res["findings"]}
    assert {"idle", "rightsizing", "egress", "storage_tiering"}.issubset(levers)


def test_check_tagging_hygiene() -> None:
    res = mod.check_tagging_hygiene(_sample_resources())
    assert res["fully_tagged"] == 1
    assert len(res["untagged_ids"]) == 2
    assert res["hygiene_score"] < 60


def test_calculate_savings_plan() -> None:
    res = mod.calculate_savings_plan(10000, waste_savings=1500, commitment_coverage_pct=30, target_coverage_pct=70, commitment_discount_pct=25)
    assert res["commitment_monthly_savings"] == 850.0
    assert res["total_monthly_savings"] == 2350.0
    assert res["annual_savings"] == 28200.0


def test_build_finops_checklist() -> None:
    res = mod.build_finops_checklist()
    assert res["count"] == 6


def test_render_finops_memo_envelope() -> None:
    out = mod.handle_tool("render_finops_memo", {"team": "Core Infra", "period": "2027-Q1", "resources": _sample_resources()})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_finops_memo"
    assert "# FinOps Cost Review Memo: Core Infra (2027-Q1)" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_finops_memo", {"team": "", "resources": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_finops_checklist", "--args", "{}"]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 6
