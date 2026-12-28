"""Unit tests for fewshot-selector plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_example_pool,
    format_fewshot_block,
    handle_tool_call,
    prune_near_duplicates,
    select_mmr,
)
from src.fewshot_selector import main


def _pool() -> list[dict]:
    return [
        {"id": "e1", "label": "billing", "input": "Customer charged twice for monthly invoice", "output": "Refund duplicate invoice.", "quality": 0.9},
        {"id": "e2", "label": "billing", "input": "Customer charged twice on monthly invoice", "output": "Issue refund.", "quality": 0.6},
        {"id": "e3", "label": "bug", "input": "Export button crashes browser tab on large table", "output": "File pagination bug.", "quality": 0.95},
        {"id": "e4", "label": "billing", "input": "Upgrade annual subscription plan quote", "output": "Send annual quote.", "quality": 0.85},
        {"id": "e5", "label": "security", "input": "Rotate expired access token immediately", "output": "Revoke and rotate.", "quality": 0.9},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-fewshot-selector"
    assert {t["name"] for t in TOOL_SPEC} == {
        "select_mmr",
        "prune_near_duplicates",
        "audit_example_pool",
        "format_fewshot_block",
    }


def test_select_mmr_diversity_and_balance():
    res = select_mmr("double charge monthly invoice refund", _pool(), k=3, lambda_param=0.6, balance_labels=True)
    assert res["selected_count"] == 3
    labels = [x["label"] for x in res["selected"]]
    assert "billing" in labels
    assert len(set(labels)) >= 2
    assert res["diversity_score"] > 0.3


def test_select_mmr_respects_token_cap():
    res = select_mmr("invoice refund", _pool(), k=5, max_tokens=20)
    assert res["tokens_used"] <= 20
    assert res["selected_count"] <= 2


def test_prune_near_duplicates_keeps_higher_quality():
    pruned = prune_near_duplicates(_pool(), similarity_threshold=0.75)
    kept_ids = {x["id"] for x in pruned["kept"]}
    assert "e1" in kept_ids
    assert "e2" not in kept_ids
    assert pruned["removed_count"] == 1
    assert pruned["removed"][0]["duplicate_of"] == "e1"


def test_audit_example_pool_flags_imbalance():
    audit = audit_example_pool(_pool())
    assert audit["example_count"] == 5
    assert audit["balance_ratio"] < 0.5
    assert audit["warnings"]


def test_format_fewshot_block_all_formats():
    subset = _pool()[:2]
    assert "<example " in format_fewshot_block(subset, fmt="xml")["text"]
    assert "### Example 1" in format_fewshot_block(subset, fmt="markdown")["text"]
    lines = format_fewshot_block(subset, fmt="jsonl")["text"].splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["label"] == "billing"


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="lambda_param"):
        select_mmr("query", _pool(), lambda_param=1.5)
    res = handle_tool_call("audit_example_pool", {"examples": _pool()})
    assert res["example_count"] == 5


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"query": "invoice refund", "examples": _pool(), "k": 2})
    assert main(["--tool", "select_mmr", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["selected_count"] == 2
