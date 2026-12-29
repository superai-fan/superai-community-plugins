"""Tests for xml-xpath-lite plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import xml_xpath_lite as mod

SAMPLE_XML = """<catalog version="1.0">
  <book id="b1" available="true">
    <title>Offline Web Guide</title>
    <price>29.95</price>
    <year>2026</year>
  </book>
  <book id="b2" available="false">
    <title>XML Tools</title>
    <price>19</price>
    <year>2025</year>
  </book>
</catalog>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-xml-xpath-lite"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_xml_summary() -> None:
    summary = mod.parse_xml_summary(SAMPLE_XML)
    assert summary["root_tag"] == "catalog"
    assert summary["element_count"] == 9
    assert summary["max_depth"] == 3
    assert summary["tag_counts"]["book"] == 2
    assert "id" in summary["attribute_keys"]


def test_query_xpath_lite_elements_text_and_attr() -> None:
    el = mod.query_xpath_lite(SAMPLE_XML, "//book[@id='b1']/title")
    assert el["match_count"] == 1
    assert el["elements"][0]["text"] == "Offline Web Guide"

    txt = mod.query_xpath_lite(SAMPLE_XML, "/catalog/book/title/text()")
    assert txt["values"] == ["Offline Web Guide", "XML Tools"]

    attrs = mod.query_xpath_lite(SAMPLE_XML, "//book/@id")
    assert attrs["values"] == ["b1", "b2"]


def test_format_xml_pretty_and_minify() -> None:
    mini = mod.format_xml(SAMPLE_XML, minify=True, sort_attrs=True)
    assert "\n" not in mini["output"]
    assert 'available="true" id="b1"' in mini["output"]

    pretty = mod.format_xml(mini["output"], indent=2, xml_declaration=True)
    assert pretty["output"].startswith("<?xml")
    assert "\n  <book" in pretty["output"]


def test_diff_xml_trees_detects_changes() -> None:
    cand = SAMPLE_XML.replace("29.95", "34.95").replace('id="b2"', 'id="b2" edition="2"')
    diff = mod.diff_xml_trees(SAMPLE_XML, cand)
    assert diff["equal"] is False
    assert len(diff["changed_text"]) == 1
    assert diff["changed_text"][0]["candidate"] == "34.95"
    assert len(diff["changed_attrs"]) == 1


def test_infer_xml_schema_types_and_bounds() -> None:
    schema = mod.infer_xml_schema(SAMPLE_XML)
    assert schema["elements"]["/catalog/book"]["occurrences"] == 2
    assert "integer" in schema["elements"]["/catalog/book/year"]["value_types"]
    assert "float" in schema["elements"]["/catalog/book/price"]["value_types"]
    assert "integer" in schema["elements"]["/catalog/book/price"]["value_types"]


def test_rejects_doctype_entity() -> None:
    evil = '<!DOCTYPE x [<!ENTITY e "1">]><x>&e;</x>'
    res = mod.handle_tool("parse_xml_summary", {"xml": evil})
    assert res["ok"] is False
    assert "DOCTYPE" in res["error"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_xml_summary", {"xml": "<broken"})["ok"] is False
    assert mod.handle_tool("query_xpath_lite", {"xml": SAMPLE_XML, "xpath": ""})["ok"] is False
    assert mod.handle_tool("query_xpath_lite", {"xml": SAMPLE_XML, "xpath": "//book", "limit": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"xml": SAMPLE_XML, "xpath": "//book/@id"})
    assert mod.main(["--tool", "query_xpath_lite", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["values"] == ["b1", "b2"]
