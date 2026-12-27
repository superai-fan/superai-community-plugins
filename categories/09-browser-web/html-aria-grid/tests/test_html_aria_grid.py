"""Tests for superai-html-aria-grid."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

GOOD_HTML = """
<div role="tablist" aria-label="Settings tabs">
  <button role="tab" id="tab-general" aria-selected="true" aria-controls="panel-general" tabindex="0">General</button>
  <button role="tab" id="tab-billing" aria-selected="false" aria-controls="panel-billing" tabindex="-1">Billing</button>
</div>
<div id="panel-general" role="tabpanel">General content</div>
<div id="panel-billing" role="tabpanel">Billing content</div>
"""

BAD_HTML = """
<div role="tablist">
  <div role="tab" tabindex="0">Tab One</div>
  <div role="tab" tabindex="0" aria-controls="missing-panel">Tab Two</div>
</div>
<input role="combobox">
<div role="listbox" aria-label="Items" aria-activedescendant="missing-opt">
  <div role="option" aria-selected="true">Alpha</div>
</div>
<div role="grid" aria-label="Empty Grid"></div>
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
    assert manifest["id"] == PLUGIN_ID == "superai-html-aria-grid"
    assert manifest["slug"] == "html-aria-grid"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_aria_widgets() -> None:
    resp = handle_tool("extract_aria_widgets", {"html": GOOD_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["widget_count"] == 1
    assert res["widgets"][0]["role"] == "tablist"
    assert res["widgets"][0]["descendant_roles"] == ["tab"]


def test_audit_widget_contracts_good_vs_bad() -> None:
    good = handle_tool("audit_widget_contracts", {"html": GOOD_HTML})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_widget_contracts", {"html": BAD_HTML})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "widget_missing_label" in codes
    assert "missing_required_aria_attr" in codes
    assert "missing_required_child_role" in codes
    assert "tablist_selected_count" in codes
    assert "item_missing_state_attr" in codes
    assert "broken_aria_ref" in codes


def test_audit_focus_contracts() -> None:
    good = handle_tool("audit_focus_contracts", {"html": GOOD_HTML})
    assert good["ok"] is True
    assert good["result"]["score"] == 100

    bad = handle_tool("audit_focus_contracts", {"html": BAD_HTML})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "multiple_tabstops_in_widget" in codes
    assert "invalid_activedescendant" in codes


def test_list_widget_requirements() -> None:
    all_req = handle_tool("list_widget_requirements", {})
    assert all_req["ok"] is True
    assert "combobox" in all_req["result"]["supported_roles"]

    single = handle_tool("list_widget_requirements", {"role": "tablist"})
    assert single["ok"] is True
    assert single["result"]["required_children"] == ["tab"]


def test_aria_grid_summary() -> None:
    good = handle_tool("aria_grid_summary", {"html": GOOD_HTML})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100

    bad = handle_tool("aria_grid_summary", {"html": BAD_HTML})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 50
    assert len(bad["result"]["recommendations"]) >= 3


def test_no_widgets_edge_case() -> None:
    resp = handle_tool("aria_grid_summary", {"html": "<main><p>Static page</p></main>"})
    assert resp["ok"] is True
    assert resp["result"]["widget_count"] == 0
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_aria_widgets", {"html": 42})["ok"] is False
    assert handle_tool("list_widget_requirements", {"role": "unknown-role"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "aria_grid_summary", "--args", json.dumps({"html": GOOD_HTML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "aria_grid_summary", "--args", "{bad"]) == 1
