"""Tests for mcp-tool-router plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mcp_tool_router as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_TOOLS = [
    {
        "name": "get_invoice",
        "description": "Retrieve invoice billing details by numeric ID.",
        "intent_tags": ["billing", "invoice"],
        "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "integer"}}, "required": ["invoice_id"]},
    },
    {
        "name": "send_email",
        "description": "Send an email message to a recipient address.",
        "intent_tags": ["email", "notify"],
        "inputSchema": {"type": "object", "properties": {"email": {"type": "string"}}, "required": ["email"]},
    },
    {
        "name": "search_docs",
        "description": "Search knowledge base documentation articles.",
        "intent_tags": ["docs", "search"],
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mcp-tool-router"
    assert manifest["slug"] == "mcp-tool-router"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/mcp-tool-router"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_route_query_selects_expected_tool() -> None:
    res = mod.route_query("fetch invoice billing 42", _TOOLS, top_k=2)
    assert res["top_tool"] == "get_invoice"
    assert "numbers" in res["signals"]
    assert res["candidates"][0]["breakdown"]["arg_extractability"] == 1.0


def test_extract_arg_signals_types() -> None:
    sig = mod.extract_arg_signals('Send "hi" to alice@example.com about https://example.com on 2026-12-26 count 5 {"a":1}')
    assert set(sig["signal_types"]) >= {"numbers", "dates", "emails", "urls", "quoted", "has_json_like"}


def test_route_query_flags_ambiguity() -> None:
    dup_tools = [
        {"name": "find_notes", "description": "Search user notes quickly."},
        {"name": "search_notes", "description": "Search user notes quickly."},
    ]
    res = mod.route_query("search notes", dup_tools, top_k=2, margin_threshold=0.2)
    assert res["ambiguous"] is True
    assert res["alert"] is not None


def test_evaluate_routing_accuracy() -> None:
    cases = [
        {"query": "get invoice 101", "expected": "get_invoice"},
        {"query": "send email to bob@example.com", "expected": "send_email"},
        {"query": "search docs for caching", "expected": "search_docs"},
    ]
    ev = mod.evaluate_routing(cases, _TOOLS, top_k=2)
    assert ev["top1_accuracy"] == 1.0
    assert ev["topk_accuracy"] == 1.0


def test_check_ambiguity_pairs_detects_close_scores() -> None:
    dup_tools = [
        {"name": "list_files", "description": "List files in workspace."},
        {"name": "show_files", "description": "List files in workspace."},
    ]
    res = mod.check_ambiguity_pairs(["list workspace files"], dup_tools, margin_threshold=0.25)
    assert res["ambiguous_count"] == 1


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("extract_arg_signals", {"query": "id 99"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("route_query", {"query": "", "tools": _TOOLS})["ok"] is False
    assert mod.handle_tool("route_query", {"query": "hi", "tools": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"query": "email bob@example.com", "tools": _TOOLS})
    assert mod.main(["--tool", "route_query", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["top_tool"] == "send_email"
