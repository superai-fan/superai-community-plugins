"""Tests for graphql-api-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import graphql_api_skill as mod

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


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-graphql-api-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: graphql-api-skill" in skill
    assert "Relay Connection" in skill and "depth" in skill.lower()


def test_audit_schema_clean_and_issues() -> None:
    clean = "type Query { orders(first: Int): OrderConnection }\ntype OrderConnection { edges: [OrderEdge] }\n"
    ok = mod.audit_schema(clean)
    assert ok["score"] == 100

    bad = (
        "type bad_type {\n  OldField: String @deprecated\n}\n"
        "type Query {\n  items: [Item!]!\n}\n"
        "type Mutation {\n  deleteItem(id: ID!): Boolean!\n}\n"
    )
    res = mod.audit_schema(bad)
    rules = {f["rule"] for f in res["findings"]}
    assert "type_not_pascal_case" in rules
    assert "field_not_camel_case" in rules
    assert "unbounded_list_use_relay_connection" in rules
    assert "scalar_mutation_return" in rules
    assert "deprecated_missing_reason" in rules


def test_analyze_query_risk() -> None:
    safe = mod.analyze_query_risk("{ user { id name } }", max_depth=5, max_complexity=50)
    assert safe["allowed"] is True
    assert safe["risk_level"] == "low"

    deep = mod.analyze_query_risk("{ a { b { c { d { e { f { g } } } } } } }", max_depth=4, max_complexity=50)
    assert deep["allowed"] is False
    assert deep["max_depth_seen"] == 7


def test_audit_nullability_and_enums() -> None:
    sdl = "enum Status {\n  active\n  CLOSED @deprecated\n}\ntype User { id: ID! name: String! email: String! role: String! }\n"
    res = mod.audit_nullability_and_enums(sdl)
    rules = {i["rule"] for i in res["issues"]}
    assert "enum_value_not_screaming_snake" in rules
    assert "enum_deprecated_missing_reason" in rules
    assert res["high_non_null_warning"] is True


def test_diff_schema_evolution() -> None:
    old_sdl = "type User { id: ID! email: String }\nenum Role { ADMIN USER }\n"
    new_sdl = "type User { id: ID! name: String }\nenum Role { ADMIN }\n"
    diff = mod.diff_schema_evolution(old_sdl, new_sdl)
    assert diff["breaking"] is True
    changes = {c["change"] for c in diff["breaking_changes"]}
    assert "removed_field" in changes
    assert "removed_enum_value" in changes


def test_render_review_report_envelope() -> None:
    out = mod.handle_tool(
        "render_review_report",
        {"title": "Orders GraphQL Review", "sdl": "type Query { orders: OrderConnection }", "sample_query": "{ orders { id } }"},
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_review_report"
    assert "# Orders GraphQL Review" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_schema", {"sdl": ""})["ok"] is False
    assert mod.handle_tool("analyze_query_risk", {"query": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "analyze_query_risk", "--args", json.dumps({"query": "{ viewer { id } }"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["allowed"] is True
