"""Unit tests for dialogue-pace-map plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_turn_taking,
    build_transition_matrix,
    detect_monologue_spikes,
    handle_tool_call,
    render_timeline_svg,
)

SAMPLE_TURNS = [
    {"speaker": "Alice", "start_sec": 0.0, "end_sec": 10.0, "text": "Intro"},
    {"speaker": "Bob", "start_sec": 9.5, "end_sec": 20.0, "text": "Overlap jump-in"},
    {"speaker": "Alice", "start_sec": 21.0, "end_sec": 48.0, "text": "Long part 1"},
    {"speaker": "Alice", "start_sec": 49.0, "end_sec": 78.0, "text": "Long part 2"},
    {"speaker": "Carol", "start_sec": 79.0, "end_sec": 92.0, "text": "Closing thought"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-dialogue-pace-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_turn_taking",
        "detect_monologue_spikes",
        "build_transition_matrix",
        "render_timeline_svg",
    }


def test_analyze_turn_taking_metrics() -> None:
    res = analyze_turn_taking(SAMPLE_TURNS)
    assert res["speaker_count"] == 3
    assert res["turn_switches"] == 3
    assert res["overlap_count"] == 1
    assert 0.7 <= res["alternation_index"] <= 0.8
    ratio_sum = sum(s["share_pct"] for s in res["speakers"])
    assert 99.0 <= ratio_sum <= 101.0


def test_detect_monologue_spikes_merges_same_speaker() -> None:
    res = detect_monologue_spikes(SAMPLE_TURNS, max_monologue_sec=45.0, merge_gap_sec=2.0)
    assert res["spike_count"] == 1
    assert res["longest_run"]["speaker"] == "Alice"
    assert res["longest_run"]["duration_sec"] == 57.0
    assert res["longest_run"]["turn_count"] == 2


def test_build_transition_matrix_counts_and_probs() -> None:
    mat = build_transition_matrix(SAMPLE_TURNS, include_self_transitions=False)
    assert mat["total_transitions"] == 3
    assert mat["counts"]["Alice"]["Bob"] == 1
    assert mat["counts"]["Alice"]["Carol"] == 1
    assert mat["counts"]["Alice"]["Alice"] == 0
    assert mat["probabilities"]["Alice"]["Bob"] == 0.5


def test_build_transition_matrix_includes_self() -> None:
    mat = build_transition_matrix(SAMPLE_TURNS, include_self_transitions=True)
    assert mat["total_transitions"] == 4
    assert mat["counts"]["Alice"]["Alice"] == 1


def test_render_timeline_svg_well_formed_zero_cdn() -> None:
    out = render_timeline_svg(SAMPLE_TURNS, title="Podcast <Ep 8>", max_monologue_sec=25.0)
    svg = out["svg"]
    assert "Podcast &lt;Ep 8&gt;" in svg
    assert 'stroke="#facc15"' in svg
    assert "cdn." not in svg and "https://" not in svg and "<script" not in svg
    ET.fromstring(svg)


def test_analyze_single_turn_edge_case() -> None:
    res = analyze_turn_taking([{"speaker": "Solo", "start_sec": 0.0, "end_sec": 5.0}])
    assert res["turn_switches"] == 0
    assert res["alternation_index"] == 0.0
    assert res["speakers"][0]["share_pct"] == 100.0


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("build_transition_matrix", {"turns": SAMPLE_TURNS})
    assert res["total_transitions"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        analyze_turn_taking([])
