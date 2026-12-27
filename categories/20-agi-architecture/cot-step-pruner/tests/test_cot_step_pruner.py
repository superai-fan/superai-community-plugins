"""Unit tests for cot-step-pruner plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_redundancy,
    compare_traces,
    extract_skeleton,
    handle_tool_call,
    prune_trace,
)
from src.cot_step_pruner import main


def _verbose_trace() -> list[str]:
    return [
        "Let me think carefully about this problem.",
        "Quarterly revenue is 100 and operating cost is 60.",
        "Quarterly revenue is 100 and operating cost is 60.",
        "Subtracting cost from revenue gives 40.",
        "Let me double check the quarterly numbers again.",
        "Quarterly revenue is 100 and operating cost is 60.",
        "Therefore the final answer is 40.",
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-cot-step-pruner"
    assert {t["name"] for t in TOOL_SPEC} == {
        "prune_trace",
        "extract_skeleton",
        "analyze_redundancy",
        "compare_traces",
    }


def test_prune_trace_drops_filler_dup_and_circular():
    res = prune_trace(_verbose_trace(), dup_threshold=0.7)
    kinds = {p["kind"] for p in res["pruned"]}
    assert "filler" in kinds
    assert "duplicate" in kinds
    assert "circular_recheck" in kinds
    assert res["kept_step_count"] == 3
    assert res["savings_ratio"] > 0.4


def test_extract_skeleton():
    sk = extract_skeleton(_verbose_trace())
    assert sk["skeleton_step_count"] == 3
    assert "1. Quarterly revenue is 100" in sk["skeleton_text"]
    assert "3. Therefore the final answer is 40." in sk["skeleton_text"]


def test_analyze_redundancy():
    stats = analyze_redundancy(_verbose_trace())
    assert stats["redundant_step_count"] == 4
    assert stats["efficiency_score"] < 50


def test_compare_traces():
    lean = ["Revenue=100, cost=60.", "Therefore profit is 40."]
    cmp_res = compare_traces(_verbose_trace(), lean)
    assert cmp_res["token_delta"] < 0
    assert cmp_res["conclusion_numbers_match"] is True


def test_zh_filler_and_conclusion():
    steps = ["让我想一想这个问题", "营收为100，成本为60", "因此最终答案是40"]
    res = prune_trace(steps)
    assert res["kept_step_count"] == 2
    assert res["pruned"][0]["kind"] == "filler"


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        prune_trace([])
    res = handle_tool_call("analyze_redundancy", {"steps": _verbose_trace()})
    assert res["step_count"] == 7


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"steps": _verbose_trace()})
    assert main(["--tool", "extract_skeleton", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["skeleton_step_count"] == 3
