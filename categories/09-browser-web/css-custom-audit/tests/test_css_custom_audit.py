"""Tests for superai-css-custom-audit."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

BAD_CSS = """
.row { display: flex; gap: 12px; width: 480px; }
.main-col { flex: 1; overflow: hidden; }
.sidebar { flex-basis: 240px; }
.hero { height: 100vh; width: 100vw; overflow: overlay; }
.panel { min-width: 600px; }
"""

GOOD_CSS = """
.row { display: flex; flex-wrap: wrap; gap: 12px; max-width: 480px; }
.main-col { flex: 1; min-width: 0; overflow: hidden; }
.hero { min-height: 100vh; min-height: 100dvh; width: 100%; }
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
    assert manifest["id"] == PLUGIN_ID == "superai-css-custom-audit"
    assert manifest["slug"] == "css-custom-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_flex_rules() -> None:
    resp = handle_tool("extract_flex_rules", {"css": BAD_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["flex_container_count"] == 1
    assert res["flex_item_count"] == 2


def test_audit_flex_antipatterns() -> None:
    resp = handle_tool("audit_flex_antipatterns", {"css": BAD_CSS})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "missing_min_width_zero" in codes
    assert "flex_truncate_without_min_zero" in codes
    assert "flex_shrink_collapse_risk" in codes
    assert "flex_row_nowrap_no_scroll" in codes
    assert "rigid_flex_container_width" in codes


def test_audit_mobile_viewport() -> None:
    resp = handle_tool("audit_mobile_viewport", {"css": BAD_CSS, "viewport_width_px": 375})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "mobile_100vh_caveat" in codes
    assert "horizontal_100vw_overflow" in codes
    assert "fixed_px_overflow_trap" in codes
    assert "deprecated_overflow_overlay" in codes
    assert resp["result"]["score"] < 50


def test_suggest_viewport_fixes() -> None:
    resp = handle_tool("suggest_viewport_fixes", {"css": BAD_CSS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["patch_count"] >= 5
    joined = " ".join(p["suggestion"] for p in res["patches"])
    assert "min-width: 0" in joined
    assert "100dvh" in joined


def test_css_layout_summary_clean_vs_bad() -> None:
    good = handle_tool("css_layout_summary", {"css": GOOD_CSS})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100

    bad = handle_tool("css_layout_summary", {"css": BAD_CSS})
    assert bad["ok"] is True
    assert bad["result"]["overall_score"] < 60


def test_empty_css_edge_case() -> None:
    resp = handle_tool("css_layout_summary", {"css": ".plain { color: black; }"})
    assert resp["ok"] is True
    assert resp["result"]["overall_score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_flex_rules", {"css": 42})["ok"] is False
    assert handle_tool("audit_mobile_viewport", {"css": GOOD_CSS, "viewport_width_px": 0})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "css_layout_summary", "--args", json.dumps({"css": GOOD_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "css_layout_summary", "--args", "bad-json"]) == 1
