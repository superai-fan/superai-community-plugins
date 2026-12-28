"""Tests for html-table-a11y plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_table_a11y as mod

GOOD_TABLE = """
<table>
  <caption>Quarterly Latency</caption>
  <thead><tr><th scope="col">Quarter</th><th scope="col">P95</th></tr></thead>
  <tbody><tr><th scope="row">Q1</th><td>120ms</td></tr></tbody>
</table>
"""

BAD_TABLE = """
<table>
  <tr><th></th><th scope="weird">Name</th></tr>
  <tr><td headers="missing_id">A</td></tr>
</table>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-table-a11y"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_tables_and_good_audit() -> None:
    ext = mod.extract_tables(GOOD_TABLE)
    assert ext["table_count"] == 1
    assert ext["tables"][0]["caption"] == "Quarterly Latency"
    assert ext["tables"][0]["max_cols"] == 2

    audit = mod.audit_table_a11y(GOOD_TABLE)
    assert audit["score"] == 100
    assert audit["grade"] == "A"


def test_audit_table_a11y_flags_bad_table() -> None:
    audit = mod.audit_table_a11y(BAD_TABLE)
    codes = {f["code"] for f in audit["findings"]}
    assert {
        "missing_caption",
        "empty_th_cell",
        "invalid_th_scope",
        "inconsistent_col_count",
        "broken_headers_ref",
    }.issubset(codes)
    assert audit["score"] < 60


def test_detect_layout_tables() -> None:
    html = '<table role="presentation"><tr><td>Layout</td></tr></table>'
    res = mod.detect_layout_tables(html)
    assert res["layout_table_count"] == 1
    assert "explicit_presentation_role" in res["tables"][0]["reasons"]


def test_verify_headers_id_map_valid() -> None:
    html = '<table><tr><th id="h1">Col</th></tr><tr><td headers="h1">Val</td></tr></table>'
    chk = mod.verify_headers_id_map(html)
    assert chk["all_valid"] is True
    assert chk["cells_with_headers_attr"] == 1


def test_generate_accessible_table_roundtrip() -> None:
    gen = mod.generate_accessible_table("Scores", ["User", "Points"], [["Alice", 99]], row_header_first_col=True)
    assert gen["audit"]["score"] == 100
    assert '<th scope="row">Alice</th>' in gen["html"]


def test_presentation_table_with_th_flagged() -> None:
    html = '<table role="presentation"><tr><th>Oops</th></tr></table>'
    res = mod.audit_table_a11y(html)
    assert any(f["code"] == "presentation_role_with_semantics" for f in res["findings"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("generate_accessible_table", {"caption": "", "headers": [], "rows": []})["ok"] is False
    assert mod.handle_tool("audit_table_a11y", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_TABLE})
    assert mod.main(["--tool", "audit_table_a11y", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
