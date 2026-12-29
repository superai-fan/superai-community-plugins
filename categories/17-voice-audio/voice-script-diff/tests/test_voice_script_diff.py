"""Unit tests for voice-script-diff plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_pickup_sheet,
    diff_voice_scripts,
    estimate_pickup_cost,
    handle_tool_call,
    verify_take_coverage,
)

OLD_ID_SCRIPT = """[C01] Host: Welcome to the audio engineering update.
[C02] Guest: Our launch window is next Monday.
[C03] Host: Stay tuned for the demo.
[C04] Guest: Thank you for listening!
"""

NEW_ID_SCRIPT = """[C01] Host: Welcome to the audio engineering update.
[C02] Guest: Our launch window is next Friday morning.
[C03] Host: Stay tuned for the live demo.
[C05] Host: Visit our notes for full details.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-voice-script-diff"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_voice_scripts",
        "build_pickup_sheet",
        "estimate_pickup_cost",
        "verify_take_coverage",
    }


def test_diff_by_cue_id_tracks_kept_modified_added_deleted() -> None:
    res = diff_voice_scripts(OLD_ID_SCRIPT, NEW_ID_SCRIPT)
    assert res["mode"] == "cue_id"
    assert res["unchanged_take_ids"] == ["C01"]
    assert res["pickup_count"] == 3
    assert res["deleted_count"] == 1
    assert res["deleted"][0]["id"] == "C04"
    mod = next(p for p in res["pickups"] if p["id"] == "C02")
    assert "~~Monday.~~" in mod["word_diff"]
    assert "**Friday morning.**" in mod["word_diff"]


def test_diff_ignore_case_and_punctuation() -> None:
    old = "[A1] Host: Hello, world!"
    new = "[A1] Host: hello world"
    strict = diff_voice_scripts(old, new)
    relaxed = diff_voice_scripts(old, new, ignore_case=True, ignore_punctuation=True)
    assert strict["pickup_count"] == 1
    assert relaxed["pickup_count"] == 0
    assert relaxed["unchanged_take_ids"] == ["A1"]


def test_diff_sequence_mode_without_explicit_ids() -> None:
    old = "Host: First line.\nGuest: Second line."
    new = "Host: First line.\nGuest: Revised second line.\nHost: Closing line."
    res = diff_voice_scripts(old, new)
    assert res["mode"] == "sequence"
    assert res["unchanged_count"] == 1
    assert res["pickup_count"] == 2


def test_build_pickup_sheet_groups_by_speaker() -> None:
    sheet = build_pickup_sheet(OLD_ID_SCRIPT, NEW_ID_SCRIPT, title="Ep 10 Pickups")
    assert sheet["pickup_count"] == 3
    assert sheet["speaker_count"] == 2
    assert "# Ep 10 Pickups" in sheet["markdown"]
    assert "## Speaker: Guest" in sheet["markdown"]
    assert "## Speaker: Host" in sheet["markdown"]
    assert "Dropped Cues" in sheet["markdown"]


def test_estimate_pickup_cost_zero_and_positive() -> None:
    same = estimate_pickup_cost(OLD_ID_SCRIPT, OLD_ID_SCRIPT)
    assert same["estimated_cost"] == 0.0
    changed = estimate_pickup_cost(OLD_ID_SCRIPT, NEW_ID_SCRIPT, rate_per_hour=120.0, setup_minutes=15.0)
    assert changed["pickup_count"] == 3
    assert changed["billable_minutes"] > 15.0
    assert changed["estimated_cost"] > 30.0


def test_verify_take_coverage_flags_missing_and_stale() -> None:
    cov = verify_take_coverage(OLD_ID_SCRIPT, NEW_ID_SCRIPT, ["C01", "C02", "C04"])
    assert cov["ready_for_mix"] is False
    assert "C03" in cov["missing_new_ids"]
    assert "C05" in cov["missing_new_ids"]
    assert cov["stale_deleted_ids"] == ["C04"]
    assert "C02" in cov["rerecord_candidates"]


def test_handle_tool_call_and_error_cases() -> None:
    out = handle_tool_call("diff_voice_scripts", {"old_script": OLD_ID_SCRIPT, "new_script": NEW_ID_SCRIPT})
    assert out["pickup_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        diff_voice_scripts("  ", NEW_ID_SCRIPT)
    with pytest.raises(ValueError, match="non-negative"):
        estimate_pickup_cost(OLD_ID_SCRIPT, NEW_ID_SCRIPT, rate_per_hour=-5.0)
