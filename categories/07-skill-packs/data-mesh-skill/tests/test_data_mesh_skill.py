"""Tests for data-mesh-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import data_mesh_skill as mod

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


def _gold_product() -> dict:
    return {
        "name": "orders_curated",
        "domain": "commerce",
        "owner": "@commerce-data",
        "tier": "gold",
        "pii_tier": "pii",
        "producer_contract": {"version": "1.0.0"},
        "ports": [{"name": "warehouse", "format": "table", "version": "v1"}],
        "slas": {"freshness_minutes": 30, "completeness_pct": 99.8, "availability_pct": 99.95},
        "catalog": {
            "description": "Curated commerce order facts",
            "tags": ["orders", "revenue"],
            "glossary_terms": ["GMV"],
            "lineage_sources": ["raw_orders"],
        },
        "controls": {"encryption": True, "masking": True, "retention_days": 365, "access_approval": True},
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-data-mesh-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: data-mesh-skill" in skill
    assert "Discoverable" in skill and "Trustworthy" in skill


def test_check_sla_and_pii() -> None:
    ok = mod.check_sla_and_pii(
        "gold",
        "pii",
        {"freshness_minutes": 30, "completeness_pct": 99.8, "availability_pct": 99.9},
        {"encryption": True, "access_approval": True, "retention_days": 180},
    )
    assert ok["sla_compliant"] is True
    assert ok["pii_compliant"] is True

    bad = mod.check_sla_and_pii("gold", "sensitive_pii", {"freshness_minutes": 180}, {})
    assert bad["sla_compliant"] is False
    assert bad["pii_compliant"] is False
    assert "missing_masking_or_tokenization" in bad["pii_issues"]


def test_audit_data_product_complete_and_sparse() -> None:
    ok = mod.audit_data_product(_gold_product())
    assert ok["error_count"] == 0
    assert ok["warning_count"] == 0

    sparse = mod.audit_data_product({"name": "draft_ds"})
    assert sparse["error_count"] >= 3


def test_validate_domain_ownership() -> None:
    res = mod.validate_domain_ownership([
        _gold_product(),
        {"name": "orders_curated", "domain": "finance", "owner": "", "catalog": {"lineage_sources": ["ghost_table"]}},
    ])
    assert res["healthy"] is False
    assert res["duplicates"] == ["orders_curated"]
    assert res["ownerless"] == ["orders_curated"]
    assert len(res["broken_lineage"]) == 1


def test_score_readiness_verdicts() -> None:
    ready = mod.score_readiness(_gold_product())
    assert ready["verdict"] == "production_ready"
    assert ready["overall_score"] == 100
    assert ready["grade"] == "A"

    inc = mod.score_readiness({"name": "x"})
    assert inc["verdict"] == "incubating"


def test_render_mesh_scorecard_envelope() -> None:
    out = mod.handle_tool("render_mesh_scorecard", {"product": _gold_product()})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_mesh_scorecard"
    assert "# Data Product Scorecard: `orders_curated`" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_sla_and_pii", {"tier": "platinum", "pii_tier": "pii", "slas": {}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_readiness", "--args", json.dumps({"product": _gold_product()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "production_ready"
