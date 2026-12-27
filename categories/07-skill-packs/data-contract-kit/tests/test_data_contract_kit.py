"""Tests for data-contract-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import data_contract_kit as mod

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


def _sample_contract() -> dict:
    return {
        "name": "orders_daily",
        "version": "1.0.0",
        "owner": "@commerce-data",
        "dataset": "warehouse.orders_daily",
        "consumers": ["@analytics", "@finance"],
        "slos": {"freshness_minutes": 60, "completeness_pct": 99.5, "retention_days": 365},
        "fields": [
            {"name": "order_id", "type": "string", "required": True, "unique": True, "description": "Unique order ID"},
            {"name": "amount_cents", "type": "integer", "required": True, "description": "Gross order total"},
            {"name": "buyer_email", "type": "string", "required": False, "pii": True, "description": "Contact email"},
        ],
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-data-contract-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: data-contract-kit" in skill
    assert "freshness" in skill and "breaking" in skill.lower()


def test_create_contract_outputs_yaml_and_markdown() -> None:
    res = mod.create_contract(
        name="events_raw",
        fields=[{"name": "event_id", "type": "string", "required": True, "unique": True, "description": "ID"}],
        consumers=["@ml"],
    )
    assert "name: events_raw" in res["yaml"]
    assert "# Data Contract: events_raw" in res["markdown"]


def test_validate_contract_valid_and_invalid() -> None:
    ok = mod.validate_contract(_sample_contract())
    assert ok["valid"] is True
    assert ok["has_pii"] is True
    assert ok["warning_count"] == 0

    bad = mod.validate_contract({
        "name": "",
        "version": "v1",
        "fields": [{"name": "x", "type": "blob"}, {"name": "x", "type": "string"}],
        "slos": {"freshness_minutes": -5, "completeness_pct": 120},
    })
    assert bad["valid"] is False
    rules = {i["rule"] for i in bad["issues"]}
    assert "missing_name" in rules
    assert "invalid_version" in rules
    assert "duplicate_field" in rules
    assert "invalid_field_type" in rules
    assert "invalid_freshness_slo" in rules


def test_diff_schema_evolution_breaking_and_nonbreaking() -> None:
    old_c = _sample_contract()
    minor_c = json.loads(json.dumps(old_c))
    minor_c["fields"].append({"name": "coupon_code", "type": "string", "required": False, "description": "Optional"})
    minor_diff = mod.diff_schema_evolution(old_c, minor_c)
    assert minor_diff["breaking"] is False
    assert minor_diff["semver_bump"] == "minor"

    major_c = json.loads(json.dumps(old_c))
    major_c["fields"] = [f for f in major_c["fields"] if f["name"] != "amount_cents"]
    major_c["slos"]["freshness_minutes"] = 180
    major_diff = mod.diff_schema_evolution(old_c, major_c)
    assert major_diff["breaking"] is True
    assert major_diff["semver_bump"] == "major"
    changes = {c["change"] for c in major_diff["breaking_changes"]}
    assert "removed_field" in changes
    assert "slo_relaxed" in changes


def test_diff_schema_widening_is_nonbreaking() -> None:
    old_c = {"fields": [{"name": "qty", "type": "integer", "required": True}]}
    new_c = {"fields": [{"name": "qty", "type": "number", "required": True}]}
    diff = mod.diff_schema_evolution(old_c, new_c)
    assert diff["breaking"] is False
    assert diff["semver_bump"] == "minor"


def test_score_maturity_levels() -> None:
    full = mod.score_maturity(_sample_contract())
    assert full["score"] == 100
    assert full["level"] == 4
    assert full["grade"] == "A"

    minimal = mod.score_maturity({"name": "t", "version": "1.0.0", "fields": [{"name": "a", "type": "string"}]})
    assert minimal["level"] <= 2
    assert len(minimal["recommendations"]) >= 2


def test_render_contract_spec_envelope() -> None:
    out = mod.handle_tool("render_contract_spec", {"contract": _sample_contract()})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_contract_spec"
    assert "```yaml" in out["result"]["markdown"]
    assert "| `order_id` |" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("create_contract", {"name": "a", "fields": []})["ok"] is False
    assert mod.handle_tool("create_contract", {"name": "a", "version": "bad", "fields": [{"name": "id", "type": "string"}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_maturity", "--args", json.dumps({"contract": _sample_contract()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["level"] == 4
