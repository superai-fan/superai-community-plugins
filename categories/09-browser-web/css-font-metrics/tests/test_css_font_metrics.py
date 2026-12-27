"""Tests for superai-css-font-metrics."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

INTER_LIKE = {
    "units_per_em": 2048,
    "ascent": 1984,
    "descent": -494,
    "line_gap": 0,
    "avg_width": 980,
}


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
    assert manifest["id"] == PLUGIN_ID == "superai-css-font-metrics"
    assert manifest["slug"] == "css-font-metrics"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_font_overrides() -> None:
    resp = handle_tool("compute_font_overrides", {"webfont": INTER_LIKE, "fallback": "arial"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["size_adjust_pct"] > 100
    assert res["ascent_override"].endswith("%")
    assert res["descent_override"].endswith("%")
    assert res["fallback_local_name"] == "Arial"


def test_generate_fallback_face_css() -> None:
    resp = handle_tool(
        "generate_fallback_face",
        {"family": "Inter Fallback", "webfont": INTER_LIKE, "fallback": "arial"},
    )
    assert resp["ok"] is True
    css = resp["result"]["css"]
    assert "@font-face" in css
    assert 'font-family: "Inter Fallback";' in css
    assert "size-adjust:" in css
    assert "ascent-override:" in css


def test_estimate_swap_cls_delta_improves() -> None:
    resp = handle_tool("estimate_swap_cls_delta", {"webfont": INTER_LIKE, "fallback": "times new roman"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["adjusted_vertical_delta_pct"] < res["unadjusted_vertical_delta_pct"]
    assert res["adjusted_horizontal_delta_pct"] < 1.0
    assert res["cls_improvement_pct"] > 0


def test_audit_typography_readability() -> None:
    bad_css = """
    body { font-size: 10px; line-height: 1.1; max-width: 110ch; }
    p { line-height: 20px; }
    .narrow { max-width: 20ch; }
    """
    resp = handle_tool("audit_typography_readability", {"css": bad_css})
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "font_size_too_small" in codes
    assert "tight_body_line_height" in codes
    assert "line_measure_too_wide" in codes
    assert "fixed_px_line_height" in codes
    assert "line_measure_too_narrow" in codes

    good_css = "body { font-size: 1rem; line-height: 1.6; max-width: 65ch; }"
    assert handle_tool("audit_typography_readability", {"css": good_css})["result"]["score"] == 100


def test_list_fallback_baselines() -> None:
    resp = handle_tool("list_fallback_baselines", {})
    assert resp["ok"] is True
    assert resp["result"]["baseline_count"] >= 4
    assert "arial" in resp["result"]["baselines"]


def test_custom_fallback_metrics_object() -> None:
    fb = {"local_name": "CustomSans", "units_per_em": 1000, "ascent": 800, "descent": -200, "avg_width": 450}
    resp = handle_tool("compute_font_overrides", {"webfont": INTER_LIKE, "fallback": fb})
    assert resp["ok"] is True
    assert resp["result"]["fallback_local_name"] == "CustomSans"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("compute_font_overrides", {"webfont": {"units_per_em": 0, "ascent": 1, "descent": -1}})["ok"] is False
    assert handle_tool("compute_font_overrides", {"webfont": INTER_LIKE, "fallback": "missing-font"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "list_fallback_baselines", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "list_fallback_baselines", "--args", "bad"]) == 1
