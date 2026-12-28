"""Unit tests for speech-cue-teleprom plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_script_pacing,
    build_teleprompter_cues,
    export_teleprompter_html,
    fit_script_to_duration,
    handle_tool_call,
)

SAMPLE_SCRIPT = """[slide:1] Welcome *everyone* to our quarterly launch demo! [pause:1s]
[slide:2] Today we walk through three major audio workflow upgrades.
[slide:2] First, *offline loudness QA* runs cleanly with zero dependencies.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-speech-cue-teleprom"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_teleprompter_cues",
        "export_teleprompter_html",
        "audit_script_pacing",
        "fit_script_to_duration",
    }


def test_build_cues_parses_slides_pauses_and_emphasis() -> None:
    plan = build_teleprompter_cues(SAMPLE_SCRIPT)
    assert plan["cue_count"] == 3
    assert plan["slide_markers"] == ["1", "2"]
    assert plan["cues"][0]["emphasis"] == ["everyone"]
    assert plan["cues"][0]["pause_after_sec"] >= 1.3
    assert plan["cues"][2]["slide"] == "2"
    assert plan["total_duration_sec"] > 8.0


def test_bilingual_script_splits_long_cue() -> None:
    long_zh = "大家好，今天我们来演示如何利用纯Python工具进行播客音频质检，包括响度检测，动态范围分析，静音段切割，以及提词器分镜自动计时与离线导出功能。"
    plan = build_teleprompter_cues(long_zh, max_cjk_per_cue=24)
    assert plan["cue_count"] >= 2
    assert plan["total_cjk_chars"] > 45


def test_export_teleprompter_html_is_zero_cdn() -> None:
    out = export_teleprompter_html(SAMPLE_SCRIPT, title="Launch <Demo>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "Launch &lt;Demo&gt;" in doc
    assert "<mark>everyone</mark>" in doc
    assert "SLIDE 1" in doc
    assert "http://" not in doc and "https://" not in doc


def test_audit_script_pacing_flags_breath_and_slide_dwell() -> None:
    dense = (
        "[slide:1] Hi!\n"
        "[slide:2] " + " ".join(["word"] * 45) + "."
    )
    report = audit_script_pacing(dense, target_sec=10.0, max_breath_sec=8.0, min_slide_dwell_sec=4.0)
    assert report["passed"] is False
    codes = {i["code"] for i in report["issues"]}
    assert "short_slide_dwell" in codes
    assert "long_breath_span" in codes
    assert "target_duration_drift" in codes


def test_fit_script_to_duration_verdicts() -> None:
    tight = fit_script_to_duration(SAMPLE_SCRIPT, target_sec=4.0)
    assert tight["verdict"] == "trim_script"
    assert tight["pace_multiplier"] > 1.25
    assert tight["en_word_delta_at_base_rate"] < 0

    roomy = fit_script_to_duration(SAMPLE_SCRIPT, target_sec=35.0)
    assert roomy["verdict"] == "expand_script"
    assert roomy["en_word_delta_at_base_rate"] > 0


def test_fit_script_handles_excessive_pauses() -> None:
    pause_heavy = "Hello [pause:5s] world [pause:5s]"
    res = fit_script_to_duration(pause_heavy, target_sec=5.0)
    assert res["verdict"] == "reduce_pauses"


def test_handle_tool_call_and_error_cases() -> None:
    res = handle_tool_call("build_teleprompter_cues", {"script": "Testing dispatch."})
    assert res["cue_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        build_teleprompter_cues("   ")
    with pytest.raises(ValueError, match="positive"):
        fit_script_to_duration("Hello", target_sec=0.0)
