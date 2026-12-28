"""Unit tests for superai-responsive-img-set."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_img_markup,
    compile_picture_html,
    compute_srcset_widths,
    estimate_payload_savings,
    handle_tool_call,
)
from src.responsive_img_set import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-responsive-img-set"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_srcset_widths",
        "compile_picture_html",
        "audit_img_markup",
        "estimate_payload_savings",
    ]


def test_compute_srcset_widths_respects_bounds() -> None:
    res = compute_srcset_widths(min_width=320, max_width=1600, source_width=1400, max_variants=6)
    assert res["widths"][0] == 320
    assert res["widths"][-1] == 1400
    assert res["widths"] == sorted(res["widths"])
    assert len(res["widths"]) <= 6


def test_compile_picture_html_hero_and_lazy() -> None:
    hero = compile_picture_html(
        base_path="/assets/hero",
        alt='Product "Hero"',
        natural_width=1600,
        natural_height=900,
        widths=[480, 960, 1600],
        priority="hero",
    )
    assert 'type="image/avif"' in hero["html"]
    assert 'type="image/webp"' in hero["html"]
    assert 'loading="eager"' in hero["html"]
    assert 'fetchpriority="high"' in hero["html"]
    assert 'width="1600" height="900"' in hero["html"]
    assert "Product &quot;Hero&quot;" in hero["html"]

    normal = compile_picture_html("/assets/card", "Card", 800, 600, priority="normal")
    assert 'loading="lazy"' in normal["html"]
    assert 'decoding="async"' in normal["html"]


def test_audit_img_markup_pass_and_fail() -> None:
    good = '<img src="/a.jpg" srcset="/a-400.jpg 400w" width="400" height="300" alt="Photo" decoding="async">'
    res_ok = audit_img_markup(good)
    assert res_ok["passed"] is True
    assert res_ok["score"] == 100

    bad = '<img src="/b.jpg" loading="lazy" fetchpriority="high">'
    res_bad = audit_img_markup(bad)
    rules = {i["rule"] for i in res_bad["issues"]}
    assert res_bad["passed"] is False
    assert {"missing-alt", "missing-dimensions", "missing-srcset", "lazy-high-priority-conflict"} <= rules


def test_estimate_payload_savings() -> None:
    res = estimate_payload_savings(source_width=2400, source_kb=680, widths=[480, 960, 1600], fmt="avif")
    assert res["avg_served_kb"] < res["source_kb"]
    assert res["savings_pct"] > 50.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Require"):
        compute_srcset_widths(min_width=1000, max_width=500)
    with pytest.raises(ValueError, match="positive"):
        compile_picture_html("/a", "A", 0, 100)


def test_single_width_edge_case() -> None:
    res = compute_srcset_widths(min_width=400, max_width=400)
    assert res["widths"] == [400]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_srcset_widths", {"min_width": 320, "max_width": 1280})
    assert res["variant_count"] >= 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
