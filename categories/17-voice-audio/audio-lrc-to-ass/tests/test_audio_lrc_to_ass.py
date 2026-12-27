"""Unit tests for audio-lrc-to-ass plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ass_script,
    convert_lrc_to_ass,
    convert_srt_to_ass,
    handle_tool_call,
    list_ass_presets,
)

ENHANCED_LRC = """[ti:Night Loop]
[00:01.00]<00:01.00>Hel<00:01.40>lo <00:01.90>world
[00:04.00]<00:04.00>Keep <00:04.50>singing
"""

TRANS_LRC = """[00:01.00]你好世界
[00:04.00]继续歌唱
"""

BILINGUAL_SRT = """1
00:00:01,000 --> 00:00:03,500
Welcome back.
欢迎回来。

2
00:00:04,000 --> 00:00:06,500
Enjoy the show.
享受节目。
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-audio-lrc-to-ass"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_ass_presets",
        "convert_lrc_to_ass",
        "convert_srt_to_ass",
        "audit_ass_script",
    }


def test_list_ass_presets_catalog() -> None:
    res = list_ass_presets()
    assert res["preset_count"] == 4
    assert "vertical_9x16" in res["presets"]


def test_convert_enhanced_lrc_to_ass_with_karaoke_and_translation() -> None:
    out = convert_lrc_to_ass(ENHANCED_LRC, translation_lrc=TRANS_LRC, title="Night Loop", preset="vertical_9x16")
    assert out["karaoke_line_count"] == 2
    assert out["dialogue_count"] == 4
    assert "\\k40" in out["ass"]
    assert "\\fad(120,180)" in out["ass"]
    assert "PlayResY: 1920" in out["ass"]
    audit = audit_ass_script(out["ass"])
    assert audit["passed"] is True
    assert audit["error_count"] == 0


def test_convert_lrc_without_karaoke_tags() -> None:
    out = convert_lrc_to_ass(ENHANCED_LRC, karaoke_tags=False, fade_in_ms=0, fade_out_ms=0)
    assert out["karaoke_line_count"] == 0
    assert "\\k" not in out["ass"]
    assert "\\fad" not in out["ass"]


def test_convert_bilingual_srt_to_ass() -> None:
    out = convert_srt_to_ass(BILINGUAL_SRT, preset="720p", fade_in_ms=100, fade_out_ms=100)
    assert out["dialogue_count"] == 4
    assert "PlayResX: 1280" in out["ass"]
    assert "Primary" in out["ass"] and "Secondary" in out["ass"]
    assert audit_ass_script(out["ass"])["passed"] is True


def test_audit_ass_detects_missing_section_and_bad_style() -> None:
    bad = "[Events]\nDialogue: 1,0:00:02.00,0:00:01.00,Ghost,,0,0,0,,Oops\n"
    rep = audit_ass_script(bad)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "missing_section" in codes
    assert "invalid_duration" in codes


def test_audit_ass_detects_unknown_style_and_overlap() -> None:
    bad = (
        "[Script Info]\n[V4+ Styles]\nStyle: Main,Arial,40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,1,2,20,20,20,1\n"
        "[Events]\n"
        "Dialogue: 0,0:00:01.00,0:00:04.00,Main,,0,0,0,,One\n"
        "Dialogue: 0,0:00:03.00,0:00:05.00,Missing,,0,0,0,,Two\n"
    )
    rep = audit_ass_script(bad)
    codes = {i["code"] for i in rep["issues"]}
    assert "unknown_style" in codes
    assert "layer_overlap" in codes


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("list_ass_presets", {})
    assert res["preset_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unknown ASS preset"):
        convert_lrc_to_ass(ENHANCED_LRC, preset="8k")
    with pytest.raises(ValueError, match="non-empty"):
        audit_ass_script("   ")
