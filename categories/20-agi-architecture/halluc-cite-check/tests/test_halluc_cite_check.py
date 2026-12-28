"""Unit tests for halluc-cite-check plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_numeric_claims,
    build_bibliography,
    handle_tool_call,
    suggest_citations,
    verify_citations,
)
from src.halluc_cite_check import main


def _sources() -> list[dict]:
    return [
        {"id": "1", "title": "Q4 Earnings", "text": "Annual revenue grew 15% and reached 80 million dollars."},
        {"id": "2", "title": "Ops Summary", "text": "System latency averaged 45 ms with zero downtime."},
        {"id": "3", "title": "Unused Note", "text": "Planned redesign starts next quarter."},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-halluc-cite-check"
    assert {t["name"] for t in TOOL_SPEC} == {
        "verify_citations",
        "suggest_citations",
        "audit_numeric_claims",
        "build_bibliography",
    }


def test_verify_citations_supported_weak_uncited_and_dangling():
    answer = (
        "Annual revenue grew 15% and reached 80 million dollars [1]. "
        "System latency dropped to 10 ms [2]. "
        "Another claim references missing source [99]. "
        "No citation here."
    )
    res = verify_citations(answer, _sources(), min_overlap=0.35)
    statuses = [s["status"] for s in res["sentences"]]
    assert statuses == ["supported", "weak_support", "dangling_citation", "uncited"]
    assert res["dangling_citations"] == ["99"]
    assert "3" in res["unused_source_ids"]


def test_suggest_citations_finds_match():
    answer = "Annual revenue grew 15% this year."
    res = suggest_citations(answer, _sources(), min_overlap=0.3)
    assert res["suggestions"][0]["recommended_sources"][0]["source_id"] == "1"


def test_audit_numeric_claims():
    res = audit_numeric_claims("Revenue hit 80 million with 99% margin [1].", _sources())
    assert res["total_numbers"] == 2
    assert res["verified_count"] == 1
    assert res["unverified_numbers"] == ["99%"]


def test_build_bibliography():
    bib = build_bibliography("Point [1]. Point [1]. Point [2].", _sources())
    assert bib["cited_sources"] == 2
    assert bib["unused_source_ids"] == ["3"]
    assert "(cited 2x)" in bib["markdown"]


def test_verify_citations_cjk_support():
    sources = [{"id": "doc1", "text": "季度营收同比增长百分之二十并完成全部交付目标"}]
    res = verify_citations("季度营收同比增长并完成交付目标 [doc1]", sources, min_overlap=0.3)
    assert res["supported_count"] == 1


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        verify_citations("   ", _sources())
    res = handle_tool_call("audit_numeric_claims", {"answer": "45 ms", "sources": _sources()})
    assert res["numeric_grounding_ratio"] == 1.0


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"answer": "System latency averaged 45 ms [2].", "sources": _sources()})
    assert main(["--tool", "verify_citations", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["supported_count"] == 1
