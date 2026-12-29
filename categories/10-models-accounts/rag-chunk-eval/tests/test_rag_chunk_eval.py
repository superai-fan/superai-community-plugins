"""Tests for superai-rag-chunk-eval."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

SAMPLE_DOC = (
    "Alpha gateway handles TLS termination and request routing cleanly. "
    "Beta cache stores hot documents for five minutes with LRU eviction.\n\n"
    "Gamma worker processes batch jobs every hour using idempotent keys. "
    "Delta monitor tracks error budgets and alerts when burn rate exceeds 2x."
)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-rag-chunk-eval"
    assert manifest["slug"] == "rag-chunk-eval"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/rag-chunk-eval"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_chunk_document_strategies() -> None:
    fixed = handle_tool("chunk_document", {"text": SAMPLE_DOC, "strategy": "fixed", "chunk_size": 80, "overlap": 20})
    sent = handle_tool("chunk_document", {"text": SAMPLE_DOC, "strategy": "sentence", "chunk_size": 100, "overlap": 0})
    para = handle_tool("chunk_document", {"text": SAMPLE_DOC, "strategy": "paragraph", "chunk_size": 200, "overlap": 0})
    assert fixed["ok"] and sent["ok"] and para["ok"]
    assert para["result"]["chunk_count"] == 2
    assert fixed["result"]["chunk_count"] >= sent["result"]["chunk_count"]


def test_evaluate_span_integrity_split_vs_intact() -> None:
    spans = [
        "Alpha gateway handles TLS termination",
        "Beta cache stores hot documents for five minutes",
        "Gamma worker processes batch jobs every hour",
    ]
    tight = handle_tool("evaluate_span_integrity", {"text": SAMPLE_DOC, "answer_spans": spans, "strategy": "fixed", "chunk_size": 45, "overlap": 0})
    wide = handle_tool("evaluate_span_integrity", {"text": SAMPLE_DOC, "answer_spans": spans, "strategy": "sentence", "chunk_size": 120, "overlap": 0})
    assert tight["ok"] is True and wide["ok"] is True
    assert wide["result"]["integrity_rate"] == 1.0
    assert tight["result"]["boundary_split_rate"] > 0.0


def test_sweep_chunk_configs_ranks_best() -> None:
    spans = ["Beta cache stores hot documents for five minutes"]
    res = handle_tool(
        "sweep_chunk_configs",
        {
            "text": SAMPLE_DOC,
            "answer_spans": spans,
            "configs": [
                {"strategy": "fixed", "chunk_size": 40, "overlap": 0},
                {"strategy": "sentence", "chunk_size": 120, "overlap": 0},
                {"strategy": "fixed", "chunk_size": 120, "overlap": 40},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["best"]["integrity_rate"] == 1.0
    assert res["result"]["best"]["overlap"] == 0


def test_recommend_chunk_size() -> None:
    spans = ["Alpha gateway handles TLS termination", "Delta monitor tracks error budgets"]
    res = handle_tool(
        "recommend_chunk_size",
        {"text": SAMPLE_DOC, "answer_spans": spans, "min_integrity": 1.0, "chunk_sizes": [60, 140, 260], "overlaps": [0, 20]},
    )
    assert res["ok"] is True
    assert res["result"]["target_met"] is True
    assert res["result"]["recommended"]["integrity_rate"] == 1.0


def test_missing_span_reported_separately() -> None:
    res = handle_tool(
        "evaluate_span_integrity",
        {"text": SAMPLE_DOC, "answer_spans": ["not present anywhere", "Alpha gateway"], "chunk_size": 120},
    )
    assert res["ok"] is True
    assert res["result"]["missing_from_doc_spans"] == 1
    assert res["result"]["integrity_rate"] == 1.0


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("chunk_document", {"text": "abc", "chunk_size": 5})["ok"] is False
    assert handle_tool("chunk_document", {"text": "hello world", "chunk_size": 20, "overlap": 20})["ok"] is False
    assert handle_tool("chunk_document", {"text": "hello world", "chunk_size": 20, "strategy": "magic"})["ok"] is False
    assert handle_tool("evaluate_span_integrity", {"text": "hello world", "answer_spans": [], "chunk_size": 20})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "chunk_document", "--args", json.dumps({"text": SAMPLE_DOC, "strategy": "paragraph", "chunk_size": 200})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["chunk_count"] == 2
    assert main(["--tool", "chunk_document", "--args", "{bad"]) == 1
