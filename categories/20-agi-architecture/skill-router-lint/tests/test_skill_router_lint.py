"""Unit tests for skill-router-lint plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_registry,
    check_intent_coverage,
    compute_tag_matrix,
    handle_tool_call,
    suggest_disambiguation,
)
from src.skill_router_lint import main


def _skills() -> list[dict]:
    return [
        {"id": "s_pdf", "category": "docs", "intent_tags": ["pdf", "report", "tool"], "summary_en": "Compile print invoices and tables into PDF reports."},
        {"id": "s_chart", "category": "docs", "intent_tags": ["pdf", "report", "chart"], "summary_en": "Render bar and line SVG charts inside reports."},
        {"id": "s_audio", "category": "audio", "intent_tags": ["wav", "loudness", "podcast"], "summary_en": "Measure podcast WAV loudness and silence gaps."},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-skill-router-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_registry",
        "check_intent_coverage",
        "suggest_disambiguation",
        "compute_tag_matrix",
    }


def test_audit_registry_detects_collisions_and_generic():
    res = audit_registry(_skills(), overlap_threshold=0.4)
    assert len(res["exact_collisions"]) == 2
    assert len(res["pairwise_overlaps"]) == 1
    assert any(w["tag"] == "tool" for w in res["generic_tag_warnings"])
    assert res["health_score"] < 80


def test_check_intent_coverage_matched_ambiguous_uncovered():
    res = check_intent_coverage(_skills(), ["podcast loudness wav", "pdf report", "orbital rocket fuel"])
    assert res["matched_unambiguous"] == 1
    assert res["ambiguous_count"] == 1
    assert res["uncovered_count"] == 1
    assert res["coverage_ratio"] == round(2 / 3, 4)


def test_suggest_disambiguation():
    s = _skills()
    res = suggest_disambiguation(s[0], s[1])
    assert "pdf" in res["shared_tags"]
    assert "invoices" in res["suggested_for_a"]
    assert "svg" in res["suggested_for_b"]


def test_compute_tag_matrix():
    mat = compute_tag_matrix(_skills())
    assert mat["skill_count"] == 3
    assert mat["reused_tag_count"] == 2
    assert mat["category_counts"]["docs"] == 2


def test_audit_registry_clean():
    clean = [
        {"id": "a", "intent_tags": ["alpha", "one"]},
        {"id": "b", "intent_tags": ["beta", "two"]},
    ]
    res = audit_registry(clean)
    assert res["health_score"] == 100
    assert res["uniqueness_ratio"] == 1.0


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        audit_registry([])
    res = handle_tool_call("compute_tag_matrix", {"skills": _skills()})
    assert res["unique_tags"] == 7


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"skills": _skills()})
    assert main(["--tool", "audit_registry", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["skill_count"] == 3
