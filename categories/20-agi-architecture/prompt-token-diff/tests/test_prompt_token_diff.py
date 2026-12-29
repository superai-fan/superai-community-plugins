"""Unit tests for prompt-token-diff plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_edit_safety,
    diff_prompt_cache,
    estimate_invalidation_cost,
    handle_tool_call,
    suggest_tail_relocation,
)
from src.prompt_token_diff import main


def _v1() -> str:
    return "Line 1 policy rule.\nLine 2 schema definition.\nLine 3 examples.\nLine 4 closing note."


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-token-diff"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_prompt_cache",
        "estimate_invalidation_cost",
        "audit_edit_safety",
        "suggest_tail_relocation",
    }


def test_diff_prompt_cache_tail_vs_head_edit():
    v1 = _v1()
    tail_v2 = v1 + "\nLine 5 extra hint."
    d_tail = diff_prompt_cache(v1, tail_v2)
    assert d_tail["cache_retained_ratio"] == 1.0
    assert d_tail["token_delta"] > 0

    head_v2 = "Updated intro!\n" + v1
    d_head = diff_prompt_cache(v1, head_v2)
    assert d_head["break_char_offset"] == 0
    assert d_head["cache_retained_ratio"] == 0.0


def test_diff_identical_prompts():
    d = diff_prompt_cache(_v1(), _v1())
    assert d["identical"] is True
    assert d["break_char_offset"] is None


def test_audit_edit_safety_grades():
    v1 = _v1()
    assert audit_edit_safety(v1, v1 + "\nTail note.")["grade"] == "cache_friendly"
    assert audit_edit_safety(v1, "New header!\n" + v1)["grade"] == "full_cache_bust"


def test_estimate_invalidation_cost():
    res = estimate_invalidation_cost(_v1(), "Brand new top!\n" + _v1(), daily_calls=10000)
    assert res["one_time_rewrite_cost_usd"] > 0
    assert res["monthly_steady_cost_delta_usd"] >= 0


def test_suggest_tail_relocation():
    v1 = _v1()
    v2 = "Dynamic timestamp note.\n" + v1
    rel = suggest_tail_relocation(v1, v2)
    assert rel["relocation_applicable"] is True
    assert rel["projected_retained_ratio"] > rel["current_retained_ratio"]
    assert rel["lines_to_move"] == ["Dynamic timestamp note."]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="positive"):
        estimate_invalidation_cost("a", "b", daily_calls=0)
    res = handle_tool_call("audit_edit_safety", {"prompt_v1": _v1(), "prompt_v2": _v1()})
    assert res["grade"] == "cache_friendly"


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"prompt_v1": _v1(), "prompt_v2": _v1() + "!"})
    assert main(["--tool", "diff_prompt_cache", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["identical"] is False
