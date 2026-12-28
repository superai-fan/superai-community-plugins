"""Unit tests for sub-cps-heatmap."""

from __future__ import annotations

import pytest

from src.sub_cps_heatmap import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_subtitle_cps,
    compare_cps_presets,
    find_fast_cues,
    handle_tool_call,
    render_cps_heatmap_svg,
)

SAMPLE_SRT = """1
00:00:00,000 --> 00:00:03,000
Hello everyone.

2
00:00:03,200 --> 00:00:05,200
This subtitle fits comfortably right here.

3
00:00:05,400 --> 00:00:06,400
Supercalifragilisticexpialidocious speed test cue!
"""


def test_analyze_subtitle_cps_buckets_and_percentiles():
    res = analyze_subtitle_cps(SAMPLE_SRT, max_cps=20.0)
    assert res["cue_count"] == 3
    assert res["cues"][0]["bucket"] == "comfort"
    assert res["cues"][2]["bucket"] == "critical"
    assert res["over_limit_count"] == 1
    assert res["max_cps"] > 40.0


def test_find_fast_cues_computes_extra_duration():
    fast = find_fast_cues(SAMPLE_SRT, max_cps=20.0)
    assert fast["fast_cue_count"] == 1
    item = fast["items"][0]
    assert item["index"] == 3
    assert item["extra_ms_needed"] > 1000


def test_render_cps_heatmap_svg_zero_cdn():
    res = render_cps_heatmap_svg(SAMPLE_SRT, max_cps=20.0, title="CPS & Speed", theme="dark")
    svg = res["svg"]
    assert svg.startswith("<svg ")
    assert "CPS &amp; Speed" in svg
    assert "<title>Cue #3:" in svg
    assert "https://" not in svg
    assert "cdn." not in svg
    assert "<script" not in svg


def test_compare_cps_presets_returns_all_four():
    res = compare_cps_presets(SAMPLE_SRT)
    names = {p["preset"] for p in res["presets"]}
    assert names == {"netflix_en", "netflix_zh", "youtube_standard", "kids_easy"}
    assert all(p["passed"] is False for p in res["presets"])


def test_webvtt_header_and_html_tag_strip():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n<i>Hello world</i>\n"
    res = analyze_subtitle_cps(vtt)
    assert res["format"] == "vtt"
    assert res["cues"][0]["text"] == "Hello world"
    assert res["cues"][0]["chars"] == 10


def test_empty_subtitle_returns_clean_stats():
    res = analyze_subtitle_cps("")
    assert res["cue_count"] == 0
    assert res["pass_rate"] == 1.0


def test_include_spaces_increases_cps():
    s = "1\n00:00:00,000 --> 00:00:01,000\na b c d e\n"
    no_sp = analyze_subtitle_cps(s, include_spaces=False)
    with_sp = analyze_subtitle_cps(s, include_spaces=True)
    assert with_sp["cues"][0]["cps"] > no_sp["cues"][0]["cps"]


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-sub-cps-heatmap"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("find_fast_cues", {"subtitle": SAMPLE_SRT, "max_cps": 20.0})
    assert out["fast_cue_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        analyze_subtitle_cps(SAMPLE_SRT, max_cps=0.0)
    with pytest.raises(ValueError, match="theme"):
        render_cps_heatmap_svg(SAMPLE_SRT, theme="amber")
