"""Unit tests for voice-pacing-svg."""

from __future__ import annotations

import pytest

from src.voice_pacing_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_speech_cadence,
    find_pacing_outliers,
    handle_tool_call,
    render_pacing_heatmap_svg,
    summarize_cadence_profile,
)

SAMPLE_SRT = """1
00:00:00,000 --> 00:00:05,000
Welcome back to our weekly engineering show where we examine clean software design.

2
00:00:08,000 --> 00:00:15,000
Today we discuss audio pacing, clear narration, and steady delivery across every chapter.

3
00:00:15,000 --> 00:00:25,000
Fast segment with many quick words packed tightly together so speaking speed spikes sharply upward now today here.
"""


def test_analyze_speech_cadence_english_windows():
    res = analyze_speech_cadence(subtitle=SAMPLE_SRT, window_sec=10.0)
    assert res["language"] == "en"
    assert res["unit"] == "WPM"
    assert res["window_count"] == 3
    assert res["windows"][0]["pause_density"] > 0.2
    assert res["mean_rate"] > 60.0


def test_analyze_speech_cadence_chinese_cpm():
    segs = [
        {"start": 0.0, "end": 10.0, "text": "大家好欢迎收听今天的音频技术播客节目我们一起来聊聊语速控制。"},
        {"start": 10.0, "end": 20.0, "text": "合理停顿能让听众更容易吸收关键信息并且提升整体完播率。"},
    ]
    res = analyze_speech_cadence(segments=segs, window_sec=10.0)
    assert res["language"] == "zh"
    assert res["unit"] == "CPM"
    assert res["window_count"] == 2
    assert res["mean_rate"] > 100.0


def test_render_pacing_heatmap_svg_zero_cdn_and_valid():
    res = render_pacing_heatmap_svg(subtitle=SAMPLE_SRT, window_sec=10.0, title="Demo & Check", theme="dark")
    svg = res["svg"]
    assert svg.startswith("<svg ")
    assert "Demo &amp; Check" in svg
    assert "<polyline" in svg
    assert "<script" not in svg
    assert "cdn." not in svg
    assert "https://" not in svg


def test_render_single_window_uses_circle():
    segs = [{"start": 0.0, "end": 5.0, "text": "One short window sample right here."}]
    res = render_pacing_heatmap_svg(segments=segs, window_sec=15.0)
    assert "<circle " in res["svg"]


def test_find_pacing_outliers_detects_slow_and_fast():
    segs = [
        {"start": 0.0, "end": 10.0, "text": "Slow start."},
        {"start": 10.0, "end": 20.0, "text": " ".join(["word"] * 40)},
    ]
    out = find_pacing_outliers(segments=segs, window_sec=10.0, language="en", tolerance_ratio=0.2)
    assert out["dragging_count"] == 1
    assert out["rushed_count"] == 1


def test_summarize_cadence_profile_balanced():
    segs = [{"start": i * 10.0, "end": (i + 1) * 10.0, "text": " ".join(["word"] * 24)} for i in range(3)]
    prof = summarize_cadence_profile(segments=segs, window_sec=10.0, language="en")
    assert prof["tempo_class"] == "balanced"
    assert abs(prof["mean_rate"] - 144.0) < 1.0
    assert prof["std_rate"] == 0.0


def test_webvtt_input_parsed_properly():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nHello listeners and welcome to episode five.\n"
    res = analyze_speech_cadence(subtitle=vtt, window_sec=10.0)
    assert res["window_count"] == 1
    assert res["windows"][0]["units"] == 7.0


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-voice-pacing-svg"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("summarize_cadence_profile", {"segments": [{"start": 0, "end": 10, "text": "hello world"}]})
    assert out["tempo_class"] == "calm"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Provide either"):
        analyze_speech_cadence()
    with pytest.raises(ValueError, match="theme"):
        render_pacing_heatmap_svg(segments=[{"start": 0, "end": 5, "text": "hi"}], theme="neon")
