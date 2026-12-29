"""Tests for tool-alias-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_alias_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {"plugin_id": "superai-alpha", "tools": ["scan_repo", "run_check", "parse_json"]},
    {"plugin_id": "superai-beta", "tools": ["scan_repo", "run-check", "parse_jsons"]},
    {"plugin_id": "superai-gamma", "tools": ["validate_schema"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-alias-audit"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_detect_tool_name_collisions() -> None:
    res = mod.detect_tool_name_collisions(CATALOG)
    assert res["has_collisions"] is True
    assert res["exact_collisions"] == [{"tool": "scan_repo", "plugins": ["superai-alpha", "superai-beta"]}]
    assert len(res["normalized_collisions"]) == 1


def test_find_similar_tool_names() -> None:
    res = mod.find_similar_tool_names(CATALOG, max_distance=2)
    assert res["similar_pair_count"] >= 2
    assert any(p["tool_a"] == "parse_json" and p["tool_b"] == "parse_jsons" for p in res["pairs"])


def test_audit_naming_conventions() -> None:
    bad = [{"plugin_id": "p", "tools": ["BadName", "run", "ab"]}]
    res = mod.audit_naming_conventions(bad)
    assert res["valid"] is False
    kinds = {v["kind"] for v in res["violations"]}
    assert "not_snake_case" in kinds
    assert "reserved_generic_name" in kinds
    assert "too_short(<3)" in kinds


def test_generate_namespaced_aliases() -> None:
    res = mod.generate_namespaced_aliases(CATALOG, only_collisions=True)
    amap = res["alias_map"]
    assert amap["superai-alpha:scan_repo"] == "alpha__scan_repo"
    assert amap["superai-beta:scan_repo"] == "beta__scan_repo"
    assert amap["superai-gamma:validate_schema"] == "validate_schema"


def test_render_namespace_report() -> None:
    rep = mod.render_namespace_report(CATALOG, title="Catalog Check")
    assert "# Catalog Check" in rep["markdown"]
    assert "alpha__scan_repo" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("detect_tool_name_collisions", {"catalog": CATALOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "detect_tool_name_collisions"

    assert mod.handle_tool("detect_tool_name_collisions", {"catalog": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_tool_name_collisions", "--args", json.dumps({"catalog": CATALOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["has_collisions"] is True

    assert mod.main(["--tool", "detect_tool_name_collisions", "--args", "{bad"]) == 2
