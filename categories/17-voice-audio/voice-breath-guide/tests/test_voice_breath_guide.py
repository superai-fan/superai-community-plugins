"""Unit tests for voice-breath-guide plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    annotate_breath_marks,
    audit_vocal_stamina,
    build_narration_guide,
    detect_tongue_twisters,
    handle_tool_call,
)

SAMPLE_SCRIPT = (
    "Always start your recording with clean levels, because listeners notice distortion right away. "
    "Next, pace every sentence clearly so complex ideas land smoothly without rushing."
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-voice-breath-guide"
    assert {t["name"] for t in TOOL_SPEC} == {
        "annotate_breath_marks",
        "detect_tongue_twisters",
        "audit_vocal_stamina",
        "build_narration_guide",
    }


def test_annotate_breath_marks_inserts_slash_and_double_slash() -> None:
    res = annotate_breath_marks(SAMPLE_SCRIPT, catch_breath_sec=3.0)
    assert res["short_breath_count"] >= 2
    assert res["full_reset_count"] == 2
    assert "/" in res["annotated_script"]
    assert "//" in res["annotated_script"]
    assert res["estimated_duration_sec"] > 8.0


def test_detect_tongue_twisters_alliteration_and_sibilants() -> None:
    twister = "Peter Piper picked purple pumpkins while six sleek swans swiftly swam."
    res = detect_tongue_twisters(twister, min_run=3)
    kinds = {a["kind"] for a in res["alerts"]}
    assert "alliteration_run" in kinds
    assert "sibilant_cluster" in kinds


def test_detect_chinese_repetition_twister() -> None:
    zh = "红凤凰粉凤凰红粉凤凰粉红凤凰。"
    res = detect_tongue_twisters(zh)
    assert any(a["kind"] == "cjk_repetition" for a in res["alerts"])


def test_audit_vocal_stamina_flags_marathon_clause() -> None:
    marathon = " ".join(["breathe"] * 34) + "."
    rep = audit_vocal_stamina(marathon, en_wpm=140.0, max_single_breath_sec=8.5)
    assert rep["passed"] is False
    assert rep["over_limit_count"] == 1
    assert rep["stamina_score"] < 85


def test_audit_vocal_stamina_short_script_passes() -> None:
    rep = audit_vocal_stamina("Short cue. Easy breath. Clean close.")
    assert rep["passed"] is True
    assert rep["stamina_score"] == 100


def test_build_narration_guide_includes_stress_and_alerts() -> None:
    script = "First always check levels! Six sleek speakers swiftly synced sound smoothly."
    guide = build_narration_guide(script, title="Studio Take 1")
    assert "# Studio Take 1" in guide["markdown"]
    assert "**First**" in guide["markdown"]
    assert "**always**" in guide["markdown"]
    assert guide["twister_alert_count"] >= 1


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("annotate_breath_marks", {"script": "Hello world. Ready now."})
    assert out["full_reset_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        annotate_breath_marks("   ")
    with pytest.raises(ValueError, match="non-empty"):
        detect_tongue_twisters("")
