"""Unit tests for subtitle-sync-qa plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_multilang_pack,
    compare_track_sync,
    detect_orphan_flashes,
    estimate_track_drift,
    handle_tool_call,
)

REF_EN = """1
00:00:01,000 --> 00:00:03,000
Welcome back.

2
00:00:05,000 --> 00:00:08,000
Today we discuss stereo imaging.

3
00:00:10,000 --> 00:00:13,000
Let us begin.
"""

GOOD_ZH = """1
00:00:01,060 --> 00:00:03,050
欢迎回来。

2
00:00:05,050 --> 00:00:08,020
今天我们聊立体声场。

3
00:00:10,060 --> 00:00:12,950
开始吧。
"""

BAD_ES = """1
00:00:02,000 --> 00:00:02,500
Bienvenidos.

2
00:00:10,700 --> 00:00:13,900
Empecemos.

3
00:00:20,000 --> 00:00:22,000
Extra cue.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-subtitle-sync-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compare_track_sync",
        "audit_multilang_pack",
        "detect_orphan_flashes",
        "estimate_track_drift",
    }


def test_compare_good_track_passes() -> None:
    rep = compare_track_sync(REF_EN, GOOD_ZH)
    assert rep["passed"] is True
    assert rep["sync_score"] == 100
    assert rep["grade"] == "A"
    assert rep["matched_count"] == 3


def test_compare_bad_track_detects_missing_extra_and_drift() -> None:
    rep = compare_track_sync(REF_EN, BAD_ES, max_offset_ms=400)
    assert rep["passed"] is False
    assert rep["missing_ref_cues"] == [2]
    assert rep["extra_target_cues"] == [3]
    assert rep["drift_violation_count"] >= 2
    assert rep["duration_anomaly_count"] >= 1


def test_audit_multilang_pack_summary() -> None:
    pack = audit_multilang_pack({"en": REF_EN, "zh": GOOD_ZH, "es": BAD_ES}, reference_lang="en")
    assert pack["language_count"] == 2
    assert pack["passed"] is False
    assert pack["failing_languages"] == ["es"]
    assert pack["reports"]["zh"]["passed"] is True


def test_detect_orphan_flashes_and_flicker_gaps() -> None:
    flashing = """1
00:00:01,000 --> 00:00:01,250
Too short

2
00:00:01,260 --> 00:00:04,000
Normal cue
"""
    rep = detect_orphan_flashes(flashing, min_flash_ms=500, min_gap_ms=40)
    assert rep["passed"] is False
    assert rep["flash_count"] == 1
    assert rep["flicker_gap_count"] == 1


def test_estimate_track_drift_constant_and_speed() -> None:
    shifted = """1
00:00:01,500 --> 00:00:03,500
A

2
00:00:05,500 --> 00:00:08,500
B

3
00:00:10,500 --> 00:00:13,500
C
"""
    d_const = estimate_track_drift(REF_EN, shifted)
    assert d_const["diagnosis"] == "constant_offset"
    assert abs(d_const["intercept_b_ms"] - 500.0) < 1.0

    stretched = """1
00:00:01,100 --> 00:00:03,100
A

2
00:00:05,500 --> 00:00:08,500
B

3
00:00:11,000 --> 00:00:14,000
C
"""
    d_speed = estimate_track_drift(REF_EN, stretched)
    assert d_speed["diagnosis"] == "linear_speed_drift"
    assert abs(d_speed["slope_a"] - 1.1) < 0.01


def test_estimate_drift_in_sync() -> None:
    res = estimate_track_drift(REF_EN, GOOD_ZH)
    assert res["diagnosis"] == "in_sync"


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("detect_orphan_flashes", {"content": GOOD_ZH})
    assert out["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="not found"):
        audit_multilang_pack({"zh": GOOD_ZH}, reference_lang="en")
    with pytest.raises(ValueError, match="At least 2"):
        estimate_track_drift("1\n00:00:01,000 --> 00:00:02,000\nOne\n", "1\n00:00:01,000 --> 00:00:02,000\nUno\n")
