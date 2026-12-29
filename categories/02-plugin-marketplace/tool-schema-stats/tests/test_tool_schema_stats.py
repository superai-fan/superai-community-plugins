"""Tests for tool-schema-stats."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_TOOLS = [
    {
        "name": "list_plugins",
        "description": "List plugins matching optional category and mode filters.",
        "inputSchema": {
            "type": "object",
            "required": ["category"],
            "properties": {
                "category": {"type": "string", "description": "Target category."},
                "mode": {"type": "string", "enum": ["local_bridge", "cloud_mcp", "hybrid"]},
            },
        },
    },
    {
        "name": "BadCamelName",
        "description": "Short",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nested": {
                    "type": "object",
                    "properties": {
                        "items": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {"deep_leaf": {"type": "string"}},
                            },
                        }
                    },
                }
            },
        },
    },
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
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
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-tool-schema-stats"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_analyze_tool_schema() -> None:
    res = handle_tool("analyze_tool_schema", {"tool": SAMPLE_TOOLS[0]})
    assert res["ok"] is True
    data = res["result"]
    assert data["top_level_props"] == 2
    assert data["required_ratio"] == 0.5
    assert data["enum_count"] == 1
    assert data["enum_value_count"] == 3
    assert data["max_depth"] == 1
    assert data["approx_tokens"] > 20


def test_audit_registry_schemas_hotspots() -> None:
    res = handle_tool("audit_registry_schemas", {"tools": SAMPLE_TOOLS, "max_depth_warn": 4})
    assert res["ok"] is True
    assert res["result"]["summary"]["hotspot_count"] == 1
    assert res["result"]["hotspots"][0]["name"] == "BadCamelName"
    assert any(f.startswith("deep_schema:") for f in res["result"]["hotspots"][0]["flags"])


def test_estimate_context_budget() -> None:
    over = handle_tool("estimate_context_budget", {"tools": SAMPLE_TOOLS, "token_budget": 100})
    assert over["ok"] is True
    assert over["result"]["over_budget"] is True
    assert len(over["result"]["prune_candidates"]) >= 1
    ok = handle_tool("estimate_context_budget", {"tools": SAMPLE_TOOLS, "token_budget": 5000})
    assert ok["result"]["over_budget"] is False
    assert ok["result"]["prune_candidates"] == []


def test_check_naming_conventions() -> None:
    dup_tools = SAMPLE_TOOLS + [{"name": "list_plugins", "description": "Duplicate."}]
    res = handle_tool("check_naming_conventions", {"tools": dup_tools})
    assert res["ok"] is True
    assert res["result"]["duplicate_names"] == ["list_plugins"]
    assert any(v["name"] == "BadCamelName" and v["issue"] == "not_snake_case" for v in res["result"]["violations"])


def test_render_schema_stats_report() -> None:
    res = handle_tool("render_schema_stats_report", {"tools": SAMPLE_TOOLS, "title": "Wave 20 Schema Stats"})
    assert res["ok"] is True
    assert "# Wave 20 Schema Stats" in res["result"]["markdown"]
    assert "BadCamelName" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("analyze_tool_schema", {})["ok"] is False
    assert handle_tool("estimate_context_budget", {"tools": SAMPLE_TOOLS, "token_budget": 0})["ok"] is False
    assert handle_tool("audit_registry_schemas", {"tools": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "check_naming_conventions", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "check_naming_conventions", "--args", json.dumps({"tools": SAMPLE_TOOLS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["summary"]["total_names"] == 2
