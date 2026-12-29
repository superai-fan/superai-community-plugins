"""Tests for media-query-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import media_query_lab as mod

SAMPLE_CSS = """
@media (min-width: 48rem) {
  .grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 767px) {
  .grid { grid-template-columns: 1fr; }
}
@media (min-width: 1024px) {
  .grid { grid-template-columns: repeat(3, 1fr); }
}
@media (prefers-color-scheme: dark) {
  body { background: #111; }
}
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-media-query-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_media_queries_normalizes_rem_to_px() -> None:
    ext = mod.extract_media_queries(SAMPLE_CSS)
    assert ext["media_count"] == 4
    assert ext["blocks"][0]["min_width_px"] == 768.0
    assert ext["blocks"][1]["max_width_px"] == 767.0
    assert ext["units_used"] == ["px", "rem"]


def test_audit_breakpoints_detects_mixed_strategy_and_units() -> None:
    audit = mod.audit_breakpoints(SAMPLE_CSS)
    codes = {i["code"] for i in audit["issues"]}
    assert audit["strategy"] == "mixed"
    assert {"mixed_strategy", "mixed_units", "fractional_gap", "missing_reduced_motion"}.issubset(codes)


def test_audit_breakpoints_impossible_range() -> None:
    css = "@media (min-width: 900px) and (max-width: 600px) { .x { color: red; } }"
    audit = mod.audit_breakpoints(css)
    assert any(i["code"] == "impossible_width_range" for i in audit["issues"])


def test_simulate_viewports_matrix() -> None:
    sim = mod.simulate_viewports(SAMPLE_CSS, color_scheme="dark")
    by_name = {r["viewport"]: r for r in sim["matrix"]}
    assert "(max-width: 767px)" in by_name["mobile"]["active_queries"]
    assert "(prefers-color-scheme: dark)" in by_name["tablet"]["active_queries"]
    assert "(min-width: 1024px)" in by_name["desktop"]["active_queries"]


def test_detect_responsive_conflicts() -> None:
    res = mod.detect_responsive_conflicts(SAMPLE_CSS)
    assert res["conflict_count"] >= 1
    assert res["conflicts"][0]["selector"] == ".grid"
    assert res["conflicts"][0]["property"] == "grid-template-columns"


def test_suggest_breakpoint_scale_rem_and_px() -> None:
    rem = mod.suggest_breakpoint_scale(unit="rem")
    assert "48rem" in rem["css_scaffold"]
    px = mod.suggest_breakpoint_scale(unit="px", breakpoints={"tab": 768, "desk": 1200})
    assert "768px" in px["css_scaffold"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("extract_media_queries", {"css": "@media (min-width: 500px) { .a { color: red; }"})["ok"] is False
    assert mod.handle_tool("suggest_breakpoint_scale", {"unit": "vw"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"unit": "px"})
    assert mod.main(["--tool", "suggest_breakpoint_scale", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["strategy"] == "mobile_first"
