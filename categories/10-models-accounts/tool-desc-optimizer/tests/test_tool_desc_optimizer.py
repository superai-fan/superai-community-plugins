"""Tests for tool-desc-optimizer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_desc_optimizer as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-desc-optimizer"
    assert manifest["slug"] == "tool-desc-optimizer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/tool-desc-optimizer"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_tool_specs_flags_issues() -> None:
    tools = [
        {
            "name": "do_stuff",
            "description": "This tool allows you to handle misc stuff in order to process things.",
            "inputSchema": {"type": "object", "properties": {"x": {}}, "required": ["missing"]},
        },
        {
            "name": "get_invoice",
            "description": "Retrieve a single invoice record by identifier.",
            "inputSchema": {"type": "object", "properties": {"id": {"type": "string", "description": "Invoice ID"}}, "required": ["id"]},
        },
    ]
    res = mod.audit_tool_specs(tools)
    assert res["tool_count"] == 2
    bad = res["reports"][0]
    codes = {i["code"] for i in bad["issues"]}
    assert {"vague_terms", "missing_param_type", "unknown_required"} <= codes
    assert bad["suggested_description"] is not None
    assert res["reports"][1]["quality_score"] == 100


def test_detect_tool_confusion_finds_overlap() -> None:
    tools = [
        {"name": "search_docs", "description": "Search project documentation articles."},
        {"name": "find_docs", "description": "Search project documentation articles."},
        {"name": "delete_user", "description": "Remove an account permanently."},
    ]
    res = mod.detect_tool_confusion(tools, threshold=0.5)
    assert res["confused_pair_count"] == 1
    assert {res["pairs"][0]["tool_a"], res["pairs"][0]["tool_b"]} == {"search_docs", "find_docs"}


def test_tighten_description_saves_tokens() -> None:
    text = "This tool allows you to easily search logs in order to diagnose failures."
    res = mod.tighten_description(text)
    assert res["tokens_saved"] > 0
    assert res["rewritten"].startswith("Search logs")
    assert "in order to" not in res["rewritten"].lower()


def test_estimate_spec_tokens_sorts_largest_first() -> None:
    tools = [
        {"name": "tiny", "description": "Ping."},
        {"name": "huge", "description": "Detailed description " * 20},
    ]
    est = mod.estimate_spec_tokens(tools)
    assert est["tool_count"] == 2
    assert est["tools"][0]["name"] == "huge"
    assert est["total_tokens"] > 30


def test_audit_tool_specs_duplicate_name() -> None:
    tools = [
        {"name": "dup", "description": "First valid tool.", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "dup", "description": "Second duplicate tool.", "inputSchema": {"type": "object", "properties": {}}},
    ]
    res = mod.audit_tool_specs(tools)
    assert any(i["code"] == "duplicate_name" for i in res["reports"][1]["issues"])


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("tighten_description", {"text": "This tool allows you to fetch data."})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("audit_tool_specs", {"tools": []})["ok"] is False
    assert mod.handle_tool("detect_tool_confusion", {"tools": [], "threshold": 0.0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"text": "Use this tool to simply format JSON."})
    assert mod.main(["--tool", "tighten_description", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["tokens_saved"] > 0
