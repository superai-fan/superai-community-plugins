"""Unit tests for ascii-cinema-craft plugin."""

from __future__ import annotations

import json

import pytest

from src.ascii_cinema_craft import (
    PLUGIN_ID,
    TOOL_SPEC,
    compile_ascii_timeline,
    export_ascii_storyboard,
    handle_tool_call,
    lint_ascii_canvas,
    render_transition,
)


def test_render_wipe_and_wipe_up_transitions() -> None:
    res = render_transition("AAAA\nAAAA", "BBBB\nBBBB", effect="wipe", steps=4)
    assert res["frame_count"] == 4
    assert res["width"] == 4
    assert res["height"] == 2
    assert res["frames"][-1] == "BBBB\nBBBB"
    assert res["frames"][0] == "BAAA\nBAAA"

    up = render_transition("AA\nAA", "BB\nBB", effect="wipe_up", steps=2)
    assert up["frames"][0] == "AA\nBB"
    assert up["frames"][1] == "BB\nBB"


def test_render_fade_scroll_typewriter_dissolve() -> None:
    fade = render_transition("####", "@@@@", effect="fade", steps=4)
    assert len(fade["frames"]) == 4
    assert fade["frames"][-1] == "@@@@"

    scroll = render_transition("1234", "abcd", effect="scroll", steps=2)
    assert scroll["frames"][0] == "34ab"
    assert scroll["frames"][1] == "abcd"

    tw = render_transition("", "HI!", effect="typewriter", steps=3)
    assert tw["frames"] == ["H  ", "HI ", "HI!"]

    d1 = render_transition("XXXX", "OOOO", effect="dissolve", steps=4, seed=99)
    d2 = render_transition("XXXX", "OOOO", effect="dissolve", steps=4, seed=99)
    assert d1["frames"] == d2["frames"]
    assert d1["frames"][-1] == "OOOO"


def test_compile_timeline_with_transitions() -> None:
    kfs = [
        {"name": "open", "art": "HELLO\nWORLD", "duration_ms": 200},
        {"name": "mid", "art": "ASCII\nCRAFT", "duration_ms": 300, "transition": {"effect": "wipe", "steps": 3, "duration_ms": 150}},
    ]
    res = compile_ascii_timeline(kfs, fps=10)
    assert res["keyframe_count"] == 2
    assert res["total_frames"] == 5
    assert res["total_duration_ms"] == 650
    assert res["timeline"][0]["kind"] == "keyframe"
    assert res["timeline"][1]["kind"] == "transition"
    assert res["timeline"][-1]["label"] == "mid"


def test_lint_canvas_detects_mismatches_and_controls() -> None:
    good = lint_ascii_canvas(["ABC\nDEF", "123\n456"], max_width=10, max_height=5, fps=12)
    assert good["valid"] is True
    assert good["issues"] == []

    bad = lint_ascii_canvas(["AB\x1b[31m", "ABCDEF"], max_width=4, max_height=2, fps=60)
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "ansi_escape" in codes
    assert "width_overflow" in codes
    assert "inconsistent_dimensions" in codes
    assert "high_fps" in codes


def test_lint_flags_non_ascii_and_del_byte() -> None:
    res = lint_ascii_canvas(["你好\x7f"])
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "del_char" in codes
    assert "non_ascii_glyphs" in codes


def test_export_storyboard_and_timing_json() -> None:
    kfs = [{"name": "s1", "art": "HI", "duration_ms": 200}, {"name": "s2", "art": "OK", "duration_ms": 200}]
    sb = export_ascii_storyboard(kfs, title="Intro", format="storyboard")
    assert "TITLE: Intro" in sb["output"]
    assert "| HI |" in sb["output"]

    tj = export_ascii_storyboard(kfs, title="Intro", format="timing_json")
    parsed = json.loads(tj["output"])
    assert parsed["title"] == "Intro"
    assert parsed["total_duration_ms"] == 400


def test_export_asciicast_v2_ndjson() -> None:
    kfs = [{"name": "f1", "art": "A\nB", "duration_ms": 100}, {"name": "f2", "art": "C\nD", "duration_ms": 200}]
    cast = export_ascii_storyboard(kfs, title="Demo", format="asciicast")
    lines = cast["output"].splitlines()
    assert len(lines) == 3
    header = json.loads(lines[0])
    assert header["version"] == 2
    assert header["title"] == "Demo"
    event0 = json.loads(lines[1])
    assert event0[0] == 0.0
    assert event0[1] == "o"


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-ascii-cinema-craft"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("render_transition", {"from_frame": "AB", "to_frame": "CD", "effect": "cut"})
    assert out["frames"] == ["CD"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid", {})
    with pytest.raises(ValueError, match="Unsupported effect"):
        render_transition("A", "B", effect="sparkle")
    with pytest.raises(ValueError, match="cannot be empty"):
        compile_ascii_timeline([])
    with pytest.raises(ValueError, match="Unsupported format"):
        export_ascii_storyboard([{"art": "X"}], format="mp4")
