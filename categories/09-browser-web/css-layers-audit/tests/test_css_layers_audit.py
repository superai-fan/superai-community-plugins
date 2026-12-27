"""Tests for superai-css-layers-audit."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

GOOD_CSS = """
@layer reset, base, components, utilities;
@layer reset { * { box-sizing: border-box; } }
@layer base { body { margin: 0; } }
@layer utilities { .hidden { display: none; } }
"""

BAD_CSS = """
@layer reset, base, base;
@layer reset { * { margin: 0 !important; } }
@layer theme { .btn { color: blue; } }
@layer { .anon { padding: 4px; } }
.leak { color: red; }
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == PLUGIN_ID == "superai-css-layers-audit"
    assert manifest["slug"] == "css-layers-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_css_layers() -> None:
    resp = handle_tool("extract_css_layers", {"css": GOOD_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["declared_order"] == ["reset", "base", "components", "utilities"]
    assert res["block_count"] == 3
    assert res["unlayered_rule_count"] == 0


def test_audit_layer_leaks_good_and_bad() -> None:
    assert handle_tool("audit_layer_leaks", {"css": GOOD_CSS})["result"]["score"] == 100
    bad = handle_tool("audit_layer_leaks", {"css": BAD_CSS})["result"]
    codes = {f["code"] for f in bad["findings"]}
    assert "duplicate_layer_order" in codes
    assert "undeclared_layer_name" in codes
    assert "anonymous_layer_block" in codes
    assert "unlayered_style_leak" in codes


def test_audit_layer_important() -> None:
    assert handle_tool("audit_layer_important", {"css": GOOD_CSS})["result"]["score"] == 100
    bad = handle_tool("audit_layer_important", {"css": BAD_CSS})["result"]
    assert bad["important_in_layer_count"] == 1


def test_compare_layer_precedence() -> None:
    res = handle_tool(
        "compare_layer_precedence",
        {"css": GOOD_CSS, "first_layer": "reset", "second_layer": "utilities"},
    )["result"]
    assert res["normal_winner"] == "utilities"
    assert res["important_winner"] == "reset"

    unl = handle_tool(
        "compare_layer_precedence",
        {"css": GOOD_CSS, "first_layer": "utilities", "second_layer": "unlayered"},
    )["result"]
    assert unl["normal_winner"] == "unlayered"
    assert unl["important_winner"] == "utilities"


def test_layers_audit_summary() -> None:
    assert handle_tool("layers_audit_summary", {"css": GOOD_CSS})["result"]["overall_score"] == 100
    bad = handle_tool("layers_audit_summary", {"css": BAD_CSS})["result"]
    assert bad["overall_score"] < 70
    assert len(bad["refactor_plan"]) == 3


def test_empty_css_edge_case() -> None:
    resp = handle_tool("layers_audit_summary", {"css": ".x { color: black; }"})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_css_layers", {"css": 42})["ok"] is False
    assert handle_tool("compare_layer_precedence", {"css": GOOD_CSS, "first_layer": "ghost", "second_layer": "base"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "layers_audit_summary", "--args", json.dumps({"css": GOOD_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "layers_audit_summary", "--args", "{bad"]) == 1
