"""Unit tests for sub-speaker-tag."""

from __future__ import annotations

import pytest

from src.sub_speaker_tag import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_sdh_subtitles,
    extract_audio_cues,
    extract_speaker_inventory,
    handle_tool_call,
    normalize_speaker_labels,
)

CLEAN_SDH = """1
00:00:00,000 --> 00:00:03,000
[music]

2
00:00:03,200 --> 00:00:06,000
[Host] Welcome back to the show.

3
00:00:06,200 --> 00:00:09,000
- [Host] Ready to begin?
- [Guest] Absolutely.
"""

MESSY_SDH = """1
00:00:00,000 --> 00:00:03,000
(Music)

2
00:00:03,200 --> 00:00:06,000
HOST: Welcome back <i>to the show.

3
00:00:06,200 --> 00:00:09,000
[Host] Ready to begin?
[Guest] Yes indeed.
"""


def test_clean_sdh_passes_audit():
    res = audit_sdh_subtitles(CLEAN_SDH, preferred_speaker_style="bracket", preferred_cue_style="square")
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_messy_sdh_flags_italics_dash_and_inconsistency():
    res = audit_sdh_subtitles(MESSY_SDH, preferred_speaker_style="bracket", preferred_cue_style="square")
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "unbalanced_italics" in codes
    assert "missing_turn_dash" in codes
    assert "inconsistent_speaker_label" in codes
    assert "speaker_style_mismatch" in codes
    assert "audio_cue_style_mismatch" in codes


def test_extract_speaker_inventory_variants():
    inv = extract_speaker_inventory(MESSY_SDH)
    by_name = {s["canonical"]: s for s in inv["speakers"]}
    assert "host" in by_name
    assert by_name["host"]["consistent"] is False
    assert set(by_name["host"]["styles"]) == {"bracket", "colon"}


def test_extract_audio_cues_counts_styles():
    mixed = CLEAN_SDH + "\n4\n00:00:09,500 --> 00:00:11,000\n(applause)\n"
    res = extract_audio_cues(mixed)
    assert res["audio_cue_count"] == 2
    assert res["style_counts"] == {"square": 1, "paren": 1}


def test_normalize_speaker_labels_to_bracket_and_square():
    res = normalize_speaker_labels(MESSY_SDH, speaker_style="bracket", cue_style="square")
    assert res["change_count"] >= 2
    assert "[music]" in res["content"]
    assert "[HOST] Welcome back" in res["content"]


def test_normalize_speaker_labels_to_colon_and_paren():
    res = normalize_speaker_labels(CLEAN_SDH, speaker_style="colon", cue_style="paren")
    assert "(music)" in res["content"]
    assert "HOST: Welcome back" in res["content"]
    assert "- GUEST: Absolutely." in res["content"]


def test_webvtt_supported():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n[Host] Hello listeners.\n"
    res = audit_sdh_subtitles(vtt)
    assert res["passed"] is True
    assert res["speaker_count"] == 1


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-sub-speaker-tag"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("extract_audio_cues", {"subtitle": CLEAN_SDH})
    assert out["audio_cue_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="Unsupported preferred_speaker_style"):
        audit_sdh_subtitles(CLEAN_SDH, preferred_speaker_style="xml")
