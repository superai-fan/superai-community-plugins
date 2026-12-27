"""Unit tests for audio-script-read."""

from __future__ import annotations

import pytest

from src.audio_script_read import (
    PLUGIN_ID,
    TOOL_SPEC,
    budget_script_sections,
    compare_language_runtimes,
    estimate_narration_time,
    handle_tool_call,
    suggest_script_trims,
)


def test_estimate_narration_time_english_with_pauses():
    text = " ".join(["word"] * 145) + ". [pause] Next sentence."
    est = estimate_narration_time(text, language="en", pace="normal", include_pauses=True)
    assert est["language"] == "en"
    assert est["unit"] == "words"
    assert est["spoken_units"] == 147
    assert est["speech_duration_sec"] > 59.0
    assert est["pause_duration_sec"] > 0.5


def test_estimate_narration_time_chinese_auto_detect():
    text = "大家好，欢迎收听今天的科技音频节目。我们将介绍多语种配音脚本时长预算方法。"
    est = estimate_narration_time(text, language="auto", pace="normal")
    assert est["language"] == "zh"
    assert est["unit"] == "chars"
    assert est["spoken_units"] >= 30
    assert est["total_duration_sec"] > 5.0


def test_estimate_narration_time_japanese_and_spanish():
    ja = estimate_narration_time("みなさんこんにちは、今日のエピソードへようこそ。", language="auto")
    assert ja["language"] == "ja"
    es = estimate_narration_time("Hola a todos, ¿cómo están hoy? Bienvenidos.", language="auto")
    assert es["language"] == "es"


def test_budget_script_sections_flags_overruns():
    res = budget_script_sections(
        target_duration_sec=30.0,
        sections=[
            {"title": "Intro", "text": " ".join(["intro"] * 40), "budget_sec": 10.0},
            {"title": "Outro", "text": " ".join(["outro"] * 40), "budget_sec": 25.0},
        ],
        language="en",
    )
    assert res["within_budget"] is False
    assert "Intro" in res["overrun_sections"]
    assert res["suggested_total_trim_units"] > 0


def test_budget_script_sections_from_markdown():
    md = """# Opening
Welcome everyone to our engineering update today.

## Highlights
We delivered three offline pure Python audio modules this sprint.
"""
    res = budget_script_sections(target_duration_sec=60.0, markdown_script=md)
    assert res["within_budget"] is True
    assert len(res["sections"]) == 2


def test_compare_language_runtimes_returns_all_four():
    res = compare_language_runtimes(" ".join(["hello"] * 60), pace="normal")
    assert res["source_language"] == "en"
    assert set(res["projections"].keys()) == {"en", "zh", "ja", "es"}
    assert res["projections"]["en"]["estimated_units"] == 60


def test_suggest_script_trims_proportional():
    res = suggest_script_trims(
        target_duration_sec=20.0,
        sections=[
            {"title": "A", "text": " ".join(["alpha"] * 60)},
            {"title": "B", "text": " ".join(["beta"] * 30)},
        ],
        language="en",
        pace="normal",
    )
    assert res["within_budget"] is False
    assert res["total_cut_units"] > 0
    cuts = {p["title"]: p["suggested_cut_units"] for p in res["trim_plan"]}
    assert cuts["A"] > cuts["B"]


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-audio-script-read"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("estimate_narration_time", {"text": "Short test line."})
    assert out["spoken_units"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported pace"):
        estimate_narration_time("Hi", pace="turbo")
    with pytest.raises(ValueError, match="positive"):
        budget_script_sections(target_duration_sec=0, sections=[{"text": "hi"}])
