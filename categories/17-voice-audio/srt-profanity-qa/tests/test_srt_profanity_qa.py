"""Unit tests for srt-profanity-qa."""

from __future__ import annotations

import pytest

from src.srt_profanity_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_compliance_report,
    handle_tool_call,
    mask_subtitle_terms,
    scan_subtitle_terms,
    summarize_term_hits,
)

SAMPLE_SRT = """1
00:00:00,000 --> 00:00:03,000
Please avoid mentioning BetaBrand during the broadcast.

2
00:00:03,500 --> 00:00:06,500
Do not use alpha or internal codename here.

3
00:00:07,000 --> 00:00:10,000
This phrase alpha-safe is approved, and 内部测试 should be masked.
"""


def test_scan_subtitle_terms_respects_boundaries_and_allowlist():
    res = scan_subtitle_terms(
        SAMPLE_SRT,
        terms=[
            {"term": "alpha", "severity": "error"},
            {"term": "内部测试", "severity": "warning"},
            "betabrand",
        ],
        allowlist=["alpha-safe"],
    )
    assert res["format"] == "srt"
    assert res["cue_count"] == 3
    assert res["hit_count"] == 3
    assert res["error_count"] == 1
    assert res["warning_count"] == 2
    assert res["passed"] is False


def test_mask_subtitle_stars_preserves_timing():
    res = mask_subtitle_terms(SAMPLE_SRT, terms=["alpha", "内部测试"], allowlist=["alpha-safe"], mask_style="stars")
    assert res["replacement_count"] == 2
    assert "00:00:03,500 --> 00:00:06,500" in res["content"]
    assert "*****" in res["content"]
    assert "****" in res["content"]
    assert "alpha-safe" in res["content"]


def test_mask_subtitle_keep_first_and_bracket_tag():
    r_first = mask_subtitle_terms(SAMPLE_SRT, terms=["BetaBrand"], mask_style="keep_first")
    assert "B********" in r_first["content"]
    r_tag = mask_subtitle_terms(SAMPLE_SRT, terms=["codename"], mask_style="bracket_tag", redacted_tag="[BEEP]")
    assert "[BEEP]" in r_tag["content"]


def test_mask_subtitle_custom_replacement():
    res = mask_subtitle_terms(
        SAMPLE_SRT,
        terms=[{"term": "codename", "replacement": "project"}],
        mask_style="custom",
    )
    assert "internal project here" in res["content"]


def test_webvtt_roundtrip_scan_and_mask():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nRestricted token demo.\n"
    res = mask_subtitle_terms(vtt, terms=["Restricted"], mask_style="bracket_tag")
    assert res["format"] == "vtt"
    assert res["content"].startswith("WEBVTT\n\n")
    assert "[REDACTED] token demo." in res["content"]


def test_summarize_term_hits_counts():
    sub = "1\n00:00:00,000 --> 00:00:02,000\nfoo foo bar\n"
    summary = summarize_term_hits(sub, terms=[{"term": "foo", "severity": "error"}, {"term": "bar", "severity": "info"}])
    assert summary["hit_count"] == 3
    assert summary["by_severity"]["error"] == 2
    assert summary["by_severity"]["info"] == 1
    assert summary["top_terms"][0] == {"term": "foo", "count": 2}


def test_build_compliance_report_clean_and_flagged():
    clean = build_compliance_report(SAMPLE_SRT, terms=["nonexistent"])
    assert clean["passed"] is True
    assert "PASS" in clean["markdown"]
    flagged = build_compliance_report(SAMPLE_SRT, terms=[{"term": "alpha", "severity": "error"}])
    assert flagged["passed"] is False
    assert "REVIEW REQUIRED" in flagged["markdown"]


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-srt-profanity-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("summarize_term_hits", {"subtitle": SAMPLE_SRT, "terms": ["codename"]})
    assert out["hit_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="non-empty"):
        scan_subtitle_terms(SAMPLE_SRT, terms=[])
    with pytest.raises(ValueError, match="Unsupported mask_style"):
        mask_subtitle_terms(SAMPLE_SRT, terms=["alpha"], mask_style="blur")
