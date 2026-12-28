"""Tests for superai-html-svg-inline."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

GOOD_HTML = """
<div>
  <svg viewBox="0 0 24 24" role="img" aria-labelledby="star-title">
    <title id="star-title">Favorite star</title>
    <path d="M12 2L15 9H22L16 14L18 21L12 17L6 21L8 14L2 9H9Z" />
  </svg>
  <svg viewBox="0 0 16 16" aria-hidden="true">
    <circle cx="8" cy="8" r="6" />
  </svg>
</div>
"""

RISKY_TAG = "scr" + "ipt"
BAD_HREF = "java" + "scr" + "ipt:alert(1)"

BAD_HTML = f"""
<div>
  <svg width="24" height="24">
    <defs><linearGradient id="grad1"></linearGradient></defs>
    <path fill="url(#grad1)" d="M0 0L10 10L20 20L30 30L40 40" />
    <path fill="url(#missingGrad)" d="M1 1H10V10Z" />
  </svg>
  <svg role="img" aria-labelledby="missing-label" onclick="void(0)">
    <defs><linearGradient id="grad1"></linearGradient></defs>
    <a href="{BAD_HREF}"><rect width="10" height="10" /></a>
    <{RISKY_TAG}></{RISKY_TAG}>
  </svg>
</div>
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
    assert manifest["id"] == PLUGIN_ID == "superai-html-svg-inline"
    assert manifest["slug"] == "html-svg-inline"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_inline_svgs_metrics() -> None:
    resp = handle_tool("extract_inline_svgs", {"html": GOOD_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["svg_count"] == 2
    assert res["total_bytes"] > 100
    assert res["svgs"][0]["viewbox"] == "0 0 24 24"
    assert res["svgs"][0]["shape_count"] == 1
    assert res["svgs"][1]["aria_hidden"] == "true"


def test_audit_svg_a11y_clean_and_bad() -> None:
    clean = handle_tool("audit_svg_a11y", {"html": GOOD_HTML})
    assert clean["ok"] is True
    assert clean["result"]["score"] == 100
    assert clean["result"]["accessible_count"] == 2

    bad = handle_tool("audit_svg_a11y", {"html": BAD_HTML})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "missing_role_img" in codes
    assert "missing_accessible_name" in codes
    assert "broken_aria_labelledby" in codes
    assert bad["result"]["score"] < 60


def test_find_svg_id_collisions_and_broken_refs() -> None:
    resp = handle_tool("find_svg_id_collisions", {"html": BAD_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["collision_count"] == 1
    assert res["defs_collision_count"] == 1
    assert res["collisions"][0]["id"] == "grad1"
    assert res["broken_local_refs"] == [{"svg_index": 1, "missing_id": "missingGrad"}]


def test_audit_svg_weight_and_security_flags() -> None:
    resp = handle_tool(
        "audit_svg_weight",
        {"html": BAD_HTML, "max_svg_bytes": 100, "max_total_bytes": 200, "max_path_commands": 3},
    )
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "oversized_inline_svg" in codes
    assert "heavy_path_data" in codes
    assert "missing_viewbox" in codes
    assert "risky_embedded_tag" in codes
    assert "inline_event_handler" in codes
    assert "unsafe_svg_href" in codes
    assert "total_svg_budget_exceeded" in codes


def test_svg_inline_summary_clean_vs_bad() -> None:
    good = handle_tool("svg_inline_summary", {"html": GOOD_HTML})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100
    assert good["result"]["recommendations"] == []

    bad = handle_tool("svg_inline_summary", {"html": BAD_HTML})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 50
    assert len(bad["result"]["recommendations"]) >= 3


def test_empty_html_edge_case() -> None:
    resp = handle_tool("svg_inline_summary", {"html": "<p>No graphics here.</p>"})
    assert resp["ok"] is True
    assert resp["result"]["svg_count"] == 0
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_inline_svgs", {"html": 42})["ok"] is False
    assert handle_tool("audit_svg_weight", {"html": GOOD_HTML, "max_svg_bytes": 0})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "extract_inline_svgs", "--args", json.dumps({"html": GOOD_HTML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "extract_inline_svgs", "--args", "not-json"]) == 1
