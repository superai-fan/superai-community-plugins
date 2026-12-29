"""Tests for superai-web-font-budget."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

GOOD_CSS = """
@font-face {
  font-family: "Inter";
  font-weight: 400 700;
  font-style: normal;
  font-display: swap;
  src: url("https://cdn.example.com/fonts/inter.woff2") format("woff2");
  unicode-range: U+0000-00FF;
}
"""

BAD_CSS = """
@font-face {
  font-family: "Noto Sans SC";
  font-weight: 400;
  src: url("https://cdn.example.com/fonts/noto.ttf") format("truetype"),
       url("https://cdn.example.com/fonts/noto.woff2") format("woff2"),
       url("https://cdn.example.com/fonts/noto.eot") format("embedded-opentype");
}
@font-face {
  font-family: "Noto Sans SC";
  font-weight: 400;
  font-display: block;
  src: url("https://cdn.example.com/fonts/noto.ttf") format("truetype");
}
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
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
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == PLUGIN_ID == "superai-web-font-budget"
    assert manifest["slug"] == "web-font-budget"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_font_faces_extracts_metadata() -> None:
    resp = handle_tool("parse_font_faces", {"css": GOOD_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["face_count"] == 1
    assert res["family_count"] == 1
    assert res["variable_face_count"] == 1
    assert res["format_counts"] == {"woff2": 1}
    assert res["faces"][0]["font_display"] == "swap"


def test_audit_font_faces_flags_issues() -> None:
    resp = handle_tool("audit_font_faces", {"css": BAD_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    codes = {f["code"] for f in res["findings"]}
    assert "missing_font_display" in codes
    assert "foit_risk_display" in codes
    assert "woff2_not_first" in codes
    assert "legacy_font_format" in codes
    assert "missing_unicode_range_cjk" in codes
    assert "duplicate_font_face" in codes
    assert res["foit_fout_risk"] == "high"
    assert res["score"] < 50


def test_audit_font_faces_clean_woff2() -> None:
    resp = handle_tool("audit_font_faces", {"css": GOOD_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["score"] == 100
    assert res["foit_fout_risk"] == "low"
    assert res["woff2_coverage_ratio"] == 1.0


def test_audit_font_preloads_checks_crossorigin_and_limits() -> None:
    html = (
        '<link rel="preload" as="font" href="https://cdn.example.com/fonts/inter.woff2" crossorigin>'
        '<link rel="preload" as="font" href="https://cdn.example.com/fonts/old.ttf">'
        '<link rel="preload" as="font" href="https://cdn.example.com/fonts/extra.woff2" crossorigin>'
    )
    resp = handle_tool("audit_font_preloads", {"html": html, "css": GOOD_CSS, "max_preloads": 2})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "missing_crossorigin" in codes
    assert "preload_non_woff2" in codes
    assert "unmatched_font_preload" in codes
    assert "excess_font_preloads" in codes


def test_evaluate_font_budget_pass_and_fail() -> None:
    ok_resp = handle_tool(
        "evaluate_font_budget",
        {"css": GOOD_CSS, "asset_sizes_kb": {"inter.woff2": 64.5}},
    )
    assert ok_resp["ok"] is True
    assert ok_resp["result"]["within_budget"] is True

    fail_resp = handle_tool(
        "evaluate_font_budget",
        {
            "css": BAD_CSS,
            "asset_sizes_kb": {"noto.woff2": 220, "extra.woff2": 150},
            "budget": {"max_faces": 1, "max_total_kb": 250},
        },
    )
    assert fail_resp["ok"] is True
    assert fail_resp["result"]["within_budget"] is False
    violated = {v["metric"] for v in fail_resp["result"]["violations"]}
    assert {"face_count", "total_kb", "max_single_kb"}.issubset(violated)


def test_font_budget_summary_recommendations() -> None:
    html = '<link rel="preload" as="font" href="https://cdn.example.com/fonts/noto.ttf">'
    resp = handle_tool("font_budget_summary", {"css": BAD_CSS, "html": html})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["overall_score"] < 70
    assert len(res["recommendations"]) >= 3


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("parse_font_faces", {"css": 123})["ok"] is False
    assert handle_tool("evaluate_font_budget", {"css": GOOD_CSS, "asset_sizes_kb": {"a.woff2": -1}})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "parse_font_faces", "--args", json.dumps({"css": GOOD_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "parse_font_faces", "--args", "{bad"]) == 1
