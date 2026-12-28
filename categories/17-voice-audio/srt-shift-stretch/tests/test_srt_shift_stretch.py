"""Unit tests for srt-shift-stretch."""

from __future__ import annotations

import pytest

from src.srt_shift_stretch import (
    PLUGIN_ID,
    TOOL_SPEC,
    calibrate_by_two_points,
    convert_subtitle_framerate,
    handle_tool_call,
    shift_subtitle_offset,
    solve_affine_transform,
)

SAMPLE_SRT = """1
00:00:10,000 --> 00:00:12,000
Opening line.

2
00:16:40,000 --> 00:16:43,000
Midpoint line.
"""


def test_solve_affine_transform_exact():
    model = solve_affine_transform("00:00:10,000", "00:00:11,000", "00:16:50,000", "00:17:31,000")
    assert abs(model["scale_a"] - 1.04) < 0.0001
    assert abs(model["offset_b_ms"] - 600.0) < 1.0


def test_calibrate_by_two_points_transforms_track():
    res = calibrate_by_two_points(SAMPLE_SRT, "00:00:10,000", "00:00:12,000", "00:16:40,000", "00:16:42,000")
    assert res["cue_count"] == 2
    assert res["scale_a"] == 1.0
    assert "00:00:12,000 --> 00:00:14,000" in res["content"]
    assert "00:16:42,000 --> 00:16:45,000" in res["content"]


def test_pal_to_film_framerate_conversion():
    res = convert_subtitle_framerate(SAMPLE_SRT, src_fps=25.0, dst_fps=23.976, offset_ms=0.0)
    assert res["scale_a"] > 1.04
    assert "00:17:22,7" in res["content"]


def test_solve_affine_detects_ntsc_pal_hint():
    # 25 / 24 = 1.041667
    model = solve_affine_transform(0, 0, 1000, 1041.667)
    assert model["closest_fps_conversion"] == "25 -> 24"


def test_shift_subtitle_offset_positive_and_clamped():
    pos = shift_subtitle_offset(SAMPLE_SRT, offset_ms=1500)
    assert "00:00:11,500 --> 00:00:13,500" in pos["content"]
    neg = shift_subtitle_offset(SAMPLE_SRT, offset_ms=-20000)
    assert "00:00:00,000 --> 00:00:00,100" in neg["content"]


def test_webvtt_header_and_dot_separator():
    vtt = "WEBVTT\n\n00:00:10.000 --> 00:00:12.000\nHello VTT.\n"
    res = shift_subtitle_offset(vtt, offset_ms=500)
    assert res["format"] == "vtt"
    assert res["content"].startswith("WEBVTT\n\n")
    assert "00:00:10.500 --> 00:00:12.500" in res["content"]


def test_identical_or_reversed_anchors_raise():
    with pytest.raises(ValueError, match="distinct"):
        solve_affine_transform(10, 10, 10, 20)
    with pytest.raises(ValueError, match="reversed"):
        solve_affine_transform(10, 50, 20, 40)


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-srt-shift-stretch"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("shift_subtitle_offset", {"subtitle": SAMPLE_SRT, "offset_ms": 250})
    assert out["offset_ms"] == 250.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        convert_subtitle_framerate(SAMPLE_SRT, src_fps=0, dst_fps=25)
