"""Tests for css-anim-perf-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_anim_perf_qa as mod

BAD_CSS = """
@keyframes slide {
  from { left: 0; box-shadow: 0 0 0 #000; filter: blur(20px); }
  to { left: 100px; box-shadow: 0 8px 24px #000; }
}
.card { transition: all 1500ms ease; }
* { will-change: transform, opacity, filter, width; }
"""

GOOD_CSS = """
@keyframes fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
.card { transition: transform 200ms ease, opacity 200ms ease; }
@media (prefers-reduced-motion: reduce) {
  .card { transition-duration: 0.01ms; }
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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-anim-perf-qa"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_classify_animated_property() -> None:
    assert mod.classify_animated_property("transform")["tier"] == "compositor"
    assert mod.classify_animated_property("width")["tier"] == "layout"
    assert mod.classify_animated_property("box-shadow")["tier"] == "paint"


def test_extract_animations() -> None:
    ext = mod.extract_animations(GOOD_CSS)
    assert ext["keyframe_count"] == 1
    assert ext["transition_count"] == 1
    assert ext["has_reduced_motion"] is True


def test_audit_animation_perf_bad_and_good() -> None:
    bad = mod.audit_animation_perf(BAD_CSS)
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "layout_thrash_keyframe",
        "paint_heavy_keyframe",
        "heavy_blur_filter",
        "transition_all",
        "long_ui_transition",
        "overbroad_will_change",
        "missing_reduced_motion",
    }.issubset(codes)
    assert bad["score"] < 30

    good = mod.audit_animation_perf(GOOD_CSS)
    assert good["score"] == 100
    assert good["grade"] == "A"


def test_suggest_gpu_rewrites() -> None:
    rew = mod.suggest_gpu_rewrites(BAD_CSS)
    assert rew["rewrite_count"] >= 3


def test_generate_reduced_motion_css() -> None:
    rm = mod.generate_reduced_motion_css(aggressive=True)
    assert "prefers-reduced-motion: reduce" in rm["css"]
    assert "0.01ms" in rm["css"]


def test_empty_css_is_clean() -> None:
    assert mod.audit_animation_perf("")["score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("extract_animations", {"css": ".a { transition: all;"})["ok"] is False
    assert mod.handle_tool("classify_animated_property", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"property": "opacity"})
    assert mod.main(["--tool", "classify_animated_property", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["gpu_friendly"] is True
