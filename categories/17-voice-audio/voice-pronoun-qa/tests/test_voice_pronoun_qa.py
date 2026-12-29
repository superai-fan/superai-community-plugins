"""Unit tests for voice-pronoun-qa."""

from __future__ import annotations

import pytest

from src.voice_pronoun_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_pronunciation_checklist,
    expand_single_value,
    find_unspoken_tokens,
    handle_tool_call,
    normalize_script_for_tts,
)


def test_normalize_english_mixed_symbols():
    text = "On 2026-12-26, release v2.1 saved $1.2M and cut latency by 45% using 3.5GB."
    res = normalize_script_for_tts(text, language="en")
    out = res["normalized_text"]
    assert res["language"] == "en"
    assert res["replacement_count"] == 5
    assert "December 26, 2026" in out
    assert "version 2 point 1" in out
    assert "1 point 2 million dollars" in out
    assert "45 percent" in out
    assert "3 point 5 gigabytes" in out


def test_normalize_chinese_auto_detect():
    text = "2026-12-26 发布 v2.1，节约 ¥1.5M 并降低 30% 延迟，仅占 120ms。"
    res = normalize_script_for_tts(text, language="auto")
    out = res["normalized_text"]
    assert res["language"] == "zh"
    assert "2026年12月26日" in out
    assert "版本2点1" in out
    assert "1点5百万" in out
    assert "百分之30" in out
    assert "120毫秒" in out


def test_glossary_expansion_applied():
    res = normalize_script_for_tts("Our API uses SQL.", language="en", glossary={"SQL": "sequel", "API": "A P I"})
    assert "A P I" in res["normalized_text"]
    assert "sequel" in res["normalized_text"]
    assert res["replacement_count"] == 2


def test_find_unspoken_tokens_orders_and_classifies():
    found = find_unspoken_tokens("Date 2026-06-01, size 48kHz, delta 10%.")
    kinds = [t["kind"] for t in found["tokens"]]
    assert kinds == ["iso_date", "unit", "percent"]


def test_expand_single_value_singular_unit():
    assert expand_single_value("1GB", language="en")["spoken"] == "1 gigabyte"
    assert expand_single_value("2GB", language="en")["spoken"] == "2 gigabytes"
    assert expand_single_value("v3.0.1", language="zh")["spoken"] == "版本3点0点1"


def test_invalid_date_falls_back_safely():
    res = expand_single_value("2026-99-40", language="en")
    assert res["spoken"] == "2026-99-40"


def test_build_pronunciation_checklist_markdown():
    chk = build_pronunciation_checklist("Saved 25% and 500ms.", language="en")
    assert chk["item_count"] == 2
    assert "| percent | `25%` | 25 percent |" in chk["markdown"]
    assert "| unit | `500ms` | 500 milliseconds |" in chk["markdown"]


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-voice-pronoun-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("expand_single_value", {"value": "45%", "language": "en"})
    assert out["spoken"] == "45 percent"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported language"):
        expand_single_value("10%", language="de")
