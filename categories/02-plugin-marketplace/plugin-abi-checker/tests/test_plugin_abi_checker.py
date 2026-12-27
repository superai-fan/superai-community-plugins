"""Tests for plugin-abi-checker plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_abi_checker as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

V1 = [
    {
        "name": "query",
        "description": "Run query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "mode": {"type": "string", "enum": ["fast", "strict"]},
            },
            "required": ["sql"],
        },
    },
    {"name": "legacy", "description": "Old tool.", "inputSchema": {"type": "object", "properties": {}}},
]

V2_BREAK = [
    {
        "name": "query",
        "description": "Run query v2.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "integer"},
                "mode": {"type": "string", "enum": ["strict"]},
            },
            "required": ["sql", "mode"],
        },
    },
    {"name": "modern", "description": "New tool.", "inputSchema": {"type": "object", "properties": {}}},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-abi-checker"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_diff_tool_spec_abi_breaking() -> None:
    res = mod.diff_tool_spec_abi(V1, V2_BREAK)
    assert res["compatible"] is False
    kinds = {c["kind"] for c in res["changes"]}
    assert "tool_removed" in kinds
    assert "tool_added" in kinds
    assert "required_param_added" in kinds
    assert "param_type_narrowed" in kinds
    assert "enum_value_removed" in kinds


def test_compute_semver_impact_levels() -> None:
    assert mod.compute_semver_impact(V1, V2_BREAK)["recommended_bump"] == "major"
    assert mod.compute_semver_impact(V1, V1)["recommended_bump"] == "none"

    v_minor = json.loads(json.dumps(V1))
    v_minor.append({"name": "extra", "description": "Extra tool.", "inputSchema": {"type": "object", "properties": {}}})
    assert mod.compute_semver_impact(V1, v_minor)["recommended_bump"] == "minor"

    v_patch = json.loads(json.dumps(V1))
    v_patch[0]["description"] = "Clearer wording."
    assert mod.compute_semver_impact(V1, v_patch)["recommended_bump"] == "patch"


def test_check_envelope_contract() -> None:
    good = [
        {"ok": True, "plugin_id": mod.PLUGIN_ID, "tool": "x", "result": {}},
        {"ok": False, "error": "boom"},
    ]
    assert mod.check_envelope_contract(good)["valid"] is True

    bad = [{"ok": True, "result": {}}, {"ok": False}]
    res = mod.check_envelope_contract(bad)
    assert res["valid"] is False
    assert len(res["violations"]) == 2


def test_audit_abi_stability() -> None:
    assert mod.audit_abi_stability(mod.TOOL_SPEC)["stable"] is True
    weak = [{"name": "x", "inputSchema": {"type": "object", "properties": {"a": {}}}}]
    res = mod.audit_abi_stability(weak)
    assert res["stable"] is False
    assert res["finding_count"] == 2


def test_render_abi_report() -> None:
    rep = mod.render_abi_report(V1, V2_BREAK, plugin_name="demo-plugin")
    assert "# ABI Compatibility Report: demo-plugin" in rep["markdown"]
    assert "**`major`**" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("audit_abi_stability", {"tool_spec": mod.TOOL_SPEC})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "audit_abi_stability"

    assert mod.handle_tool("check_envelope_contract", {"responses": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_semver_impact", "--args", json.dumps({"old_spec": V1, "new_spec": V1})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["recommended_bump"] == "none"

    assert mod.main(["--tool", "compute_semver_impact", "--args", "{bad"]) == 2
