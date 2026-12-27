"""Unit tests for podcast-ad-marker plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ad_placement,
    export_ad_cue_sheet,
    find_ad_markers,
    handle_tool_call,
    score_candidate_breaks,
)

LONG_TRANSCRIPT = """[00:00 - 00:40] Host: Welcome to Signal Craft. Today we explore audio filters and room acoustics.
[00:40 - 02:10] Guest: Room reflections can muddy speech clarity unless you place absorbers early.
[02:11 - 03:20] Host: That makes sense and what about digital processing right after,
[03:20 - 04:00] Guest: Digital EQ helps clean up rumble and harshness cleanly.
[04:03 - 05:30] Host: Next up, let's switch to subtitle timing and distribution workflows!
[05:30 - 07:00] Guest: Accurate bilingual captions keep global audiences engaged across devices.
[07:04 - 08:30] Host: Moving on, another topic is loudness consistency across streaming platforms.
[08:30 - 09:30] Guest: Always measure integrated LUFS before exporting the final episode master.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-ad-marker"
    assert {t["name"] for t in TOOL_SPEC} == {
        "find_ad_markers",
        "score_candidate_breaks",
        "audit_ad_placement",
        "export_ad_cue_sheet",
    }


def test_score_candidate_breaks_prefers_pause_and_transition() -> None:
    res = score_candidate_breaks(LONG_TRANSCRIPT)
    assert res["candidate_count"] == 7
    top = res["candidates"][0]
    assert top["score"] > 5.0
    assert "sentence_end" in top["reasons"]
    assert any("transition_phrase" in r for r in [c["reasons"] for c in res["candidates"][:2]])


def test_find_ad_markers_respects_spacing_and_edges() -> None:
    plan = find_ad_markers(
        LONG_TRANSCRIPT,
        target_midrolls=2,
        edge_buffer_sec=90.0,
        min_spacing_sec=150.0,
    )
    assert plan["markers"][0]["slot"] == "pre-roll"
    assert plan["markers"][-1]["slot"] == "post-roll"
    mids = [m for m in plan["markers"] if m["slot"] == "mid-roll"]
    assert len(mids) == 2
    assert mids[1]["timestamp_sec"] - mids[0]["timestamp_sec"] >= 150.0
    for m in mids:
        assert 90.0 <= m["timestamp_sec"] <= plan["total_duration_sec"] - 90.0


def test_silence_intervals_boost_candidate_score() -> None:
    plain = score_candidate_breaks(LONG_TRANSCRIPT)
    boosted = score_candidate_breaks(
        LONG_TRANSCRIPT,
        silence_intervals=[{"start_sec": 40.0, "end_sec": 43.0}],
    )
    p_cand = next(c for c in plain["candidates"] if 39.0 <= c["timestamp_sec"] <= 41.0)
    b_cand = next(c for c in boosted["candidates"] if 39.0 <= c["timestamp_sec"] <= 41.0)
    assert b_cand["score"] > p_cand["score"]


def test_audit_ad_placement_catches_mid_sentence_and_spacing() -> None:
    rep = audit_ad_placement(
        LONG_TRANSCRIPT,
        marker_timestamps_sec=[20.0, 100.0, 130.0, 999.0],
        edge_buffer_sec=60.0,
        min_spacing_sec=120.0,
    )
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "edge_buffer_violation" in codes
    assert "mid_sentence_cut" in codes
    assert "spacing_too_tight" in codes
    assert "out_of_bounds" in codes


def test_audit_clean_placement_passes() -> None:
    rep = audit_ad_placement(LONG_TRANSCRIPT, marker_timestamps_sec=[241.5, 422.0])
    assert rep["passed"] is True
    assert rep["error_count"] == 0


def test_export_ad_cue_sheet_markdown() -> None:
    sheet = export_ad_cue_sheet(LONG_TRANSCRIPT, title="Ep 99 Ads", target_midrolls=1)
    assert "# Ep 99 Ads" in sheet["markdown"]
    assert "| pre-roll |" in sheet["markdown"]
    assert "| mid-roll |" in sheet["markdown"]
    assert "| post-roll |" in sheet["markdown"]


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("find_ad_markers", {"transcript": LONG_TRANSCRIPT, "target_midrolls": 1})
    assert res["midroll_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="at least 2"):
        score_candidate_breaks("[00:00] Host: Only one line.")
