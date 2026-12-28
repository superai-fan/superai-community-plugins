"""Unit tests for ssml-speech-craft plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_ssml,
    compile_script_to_ssml,
    estimate_ssml_duration,
    handle_tool_call,
    validate_ssml,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ssml-speech-craft"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_ssml",
        "compile_script_to_ssml",
        "estimate_ssml_duration",
        "validate_ssml",
    }


def test_build_ssml_escapes_xml_and_validates() -> None:
    segments = [
        {"type": "text", "text": "Welcome to R&D <Audio> Lab. "},
        {"type": "break", "time_ms": 500},
        {"type": "emphasis", "level": "strong", "text": "Key update:"},
        {"type": "prosody", "rate": "slow", "pitch": "+5%", "volume": "loud", "text": " listen carefully."},
        {"type": "say_as", "interpret_as": "digits", "text": "2026"},
        {"type": "phoneme", "alphabet": "ipa", "ph": "təˈmeɪtoʊ", "text": "tomato"},
        {"type": "sub", "alias": "World Wide Web Consortium", "text": "W3C"},
    ]
    res = build_ssml(segments, lang="en-US", voice="en-US-Studio")
    assert "&amp;" in res["ssml"]
    assert "&lt;Audio&gt;" in res["ssml"]
    assert res["segment_count"] == 7
    assert res["estimated_duration_sec"] > 2.0
    check = validate_ssml(res["ssml"])
    assert check["passed"] is True
    assert check["error_count"] == 0


def test_compile_inline_script_markup() -> None:
    script = (
        "Hello *everyone*! [pause:400ms] Code is [say:digits]4096[/say].\n\n"
        "[rate:slow]Take a breath[/rate] and pronounce [ph:ˈɛs.ɛs.ɛm.ɛl]SSML[/ph]."
    )
    res = compile_script_to_ssml(script, lang="en-US", paragraph_break_ms=600)
    assert res["paragraph_count"] == 2
    assert '<emphasis level="moderate">everyone</emphasis>' in res["ssml"]
    assert '<break time="400ms"/>' in res["ssml"]
    assert '<break time="600ms"/>' in res["ssml"]
    assert '<say-as interpret-as="digits">4096</say-as>' in res["ssml"]
    assert validate_ssml(res["ssml"])["passed"] is True


def test_estimate_duration_accounts_for_breaks_and_rate() -> None:
    slow = '<speak><prosody rate="50%">One two three four five six.</prosody><break time="1000ms"/></speak>'
    fast = '<speak><prosody rate="200%">One two three four five six.</prosody><break time="1000ms"/></speak>'
    est_slow = estimate_ssml_duration(slow)
    est_fast = estimate_ssml_duration(fast)
    assert est_slow["break_duration_sec"] == 1.0
    assert est_slow["speech_duration_sec"] > est_fast["speech_duration_sec"] * 2.0


def test_estimate_bilingual_chinese_and_english_duration() -> None:
    ssml = '<speak xml:lang="zh-CN">大家好，欢迎来到今天的音频工具演示。<break time="500ms"/>Let us start!</speak>'
    est = estimate_ssml_duration(ssml)
    assert est["cjk_char_count"] >= 14
    assert est["en_word_count"] == 3
    assert est["break_duration_sec"] == 0.5
    assert est["total_duration_sec"] > 4.0


def test_validate_ssml_catches_bad_tags_and_attributes() -> None:
    bad = (
        '<speak><bogus>x</bogus>'
        '<break time="9000ms" strength="mega"/>'
        '<emphasis level="extreme">hi</emphasis>'
        '<prosody rate="warp" pitch="bad" volume="loudest">'
        '<prosody rate="slow"><prosody rate="fast">deep</prosody></prosody></prosody>'
        '<say-as interpret-as="unknown">1</say-as>'
        '<phoneme alphabet="ipa">word</phoneme>'
        '<sub>missing alias</sub></speak>'
    )
    report = validate_ssml(bad, max_break_ms=5000)
    assert report["passed"] is False
    codes = {i["code"] for i in report["issues"]}
    assert "unsupported_tag" in codes
    assert "break_too_long" in codes
    assert "invalid_break_strength" in codes
    assert "invalid_emphasis_level" in codes
    assert "invalid_rate" in codes
    assert "deep_nested_prosody" in codes
    assert "invalid_say_as" in codes
    assert "missing_phoneme_ph" in codes
    assert "missing_sub_alias" in codes


def test_rejects_doctype_and_invalid_root() -> None:
    with pytest.raises(ValueError, match="DOCTYPE/ENTITY"):
        validate_ssml("<!DOCTYPE speak><speak>hi</speak>")
    with pytest.raises(ValueError, match="Root SSML element"):
        validate_ssml("<voice>hi</voice>")


def test_handle_tool_call_and_error_cases() -> None:
    out = handle_tool_call("build_ssml", {"segments": [{"type": "text", "text": "Ready."}]})
    assert "<speak" in out["ssml"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent", {})
    with pytest.raises(ValueError, match="Unsupported SSML segment"):
        build_ssml([{"type": "script"}])
    with pytest.raises(ValueError, match="non-empty"):
        compile_script_to_ssml("   ")
