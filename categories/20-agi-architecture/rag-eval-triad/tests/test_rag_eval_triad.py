"""Unit tests for rag-eval-triad plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_score_triad,
    diagnose_failure_mode,
    find_evidence_spans,
    handle_tool_call,
    score_rag_triad,
)
from src.rag_eval_triad import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rag-eval-triad"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_rag_triad",
        "batch_score_triad",
        "find_evidence_spans",
        "diagnose_failure_mode",
    }


def test_score_rag_triad_healthy_case():
    res = score_rag_triad(
        query="What was quarterly revenue growth?",
        contexts=["Quarterly revenue growth reached 18% this year."],
        answer="Quarterly revenue growth reached 18%.",
        reference="Quarterly revenue growth reached 18%.",
    )
    assert res["faithfulness"] >= 0.9
    assert res["answer_relevance"] >= 0.9
    assert res["context_precision"] == 1.0
    assert res["context_recall"] == 1.0
    assert diagnose_failure_mode(res)["failure_mode"] == "healthy"


def test_score_rag_triad_detects_hallucination():
    res = score_rag_triad(
        query="What was quarterly revenue?",
        contexts=["Quarterly revenue reached 42 million."],
        answer="Quarterly revenue jumped to 99 million with huge margin.",
    )
    assert "99" in res["unsupported_numbers"]
    assert res["faithfulness"] < 0.7


def test_diagnose_all_failure_modes():
    assert diagnose_failure_mode({"context_recall": 0.1, "context_precision": 1.0, "faithfulness": 1.0, "answer_relevance": 1.0})["failure_mode"] == "retrieval_miss"
    assert diagnose_failure_mode({"context_recall": 1.0, "context_precision": 0.2, "faithfulness": 1.0, "answer_relevance": 1.0})["failure_mode"] == "context_noise"
    assert diagnose_failure_mode({"context_recall": 1.0, "context_precision": 1.0, "faithfulness": 0.2, "answer_relevance": 1.0})["failure_mode"] == "hallucination"
    assert diagnose_failure_mode({"context_recall": 1.0, "context_precision": 1.0, "faithfulness": 1.0, "answer_relevance": 0.2})["failure_mode"] == "off_topic"


def test_find_evidence_spans():
    spans = find_evidence_spans("Alpha grew 5%. Beta dropped 2%.", ["Beta dropped 2% last quarter.", "Alpha grew 5% today."])
    assert spans["alignments"][0]["best_context_index"] == 1
    assert spans["alignments"][1]["best_context_index"] == 0


def test_batch_score_triad():
    cases = [
        {"id": "c1", "query": "revenue growth", "contexts": ["revenue growth 10%"], "answer": "revenue growth 10%"},
        {"id": "c2", "query": "latency target", "contexts": ["unrelated weather note"], "answer": "latency is 50ms"},
    ]
    res = batch_score_triad(cases)
    assert res["case_count"] == 2
    assert "healthy" in res["failure_mode_counts"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        batch_score_triad([])
    res = handle_tool_call("diagnose_failure_mode", {"triad_score": {"faithfulness": 0.9, "answer_relevance": 0.9, "context_precision": 0.9, "context_recall": 0.9}})
    assert res["failure_mode"] == "healthy"


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"query": "uptime", "contexts": ["Service uptime is 99.9%"], "answer": "Uptime is 99.9%"})
    assert main(["--tool", "score_rag_triad", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["overall_score"] >= 0.8
