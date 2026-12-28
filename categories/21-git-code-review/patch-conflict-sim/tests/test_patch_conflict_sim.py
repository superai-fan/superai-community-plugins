"""Unit tests for patch_conflict_sim."""

from __future__ import annotations

import json
import pytest

from src.patch_conflict_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    plan_branch_merge_order,
    predict_patch_overlaps,
    preview_conflict_resolution,
    three_way_merge,
)


def test_three_way_merge_clean_non_overlapping() -> None:
    base = "line1\nline2\nline3\nline4\n"
    ours = "LINE1\nline2\nline3\nline4\n"
    theirs = "line1\nline2\nline3\nLINE4\n"
    res = three_way_merge(base, ours, theirs)
    assert res["clean_merge"] is True
    assert res["conflict_count"] == 0
    assert res["merged_text"] == "LINE1\nline2\nline3\nLINE4\n"


def test_three_way_merge_identical_edits_converge() -> None:
    base = "a\nb\nc\n"
    ours = "a\nB\nc\n"
    theirs = "a\nB\nc\n"
    res = three_way_merge(base, ours, theirs)
    assert res["clean_merge"] is True
    assert res["merged_text"] == "a\nB\nc\n"


def test_three_way_merge_conflict_markers_and_diff3() -> None:
    base = "a\nb\nc\n"
    ours = "a\nOURS_B\nc\n"
    theirs = "a\nTHEIRS_B\nc\n"
    res = three_way_merge(base, ours, theirs, include_base=True)
    assert res["clean_merge"] is False
    assert res["conflict_count"] == 1
    assert "<<<<<<< OURS" in res["merged_text"]
    assert "||||||| BASE" in res["merged_text"]
    assert ">>>>>>> THEIRS" in res["merged_text"]


def test_preview_conflict_resolution_strategies() -> None:
    merged = three_way_merge("a\nb\nc\n", "a\nX\nc\n", "a\nY\nc\n")["merged_text"]
    r_ours = preview_conflict_resolution(merged, strategy="ours")
    r_theirs = preview_conflict_resolution(merged, strategy="theirs")
    r_union = preview_conflict_resolution(merged, strategy="union")
    assert r_ours["resolved_text"] == "a\nX\nc\n"
    assert r_theirs["resolved_text"] == "a\nY\nc\n"
    assert r_union["resolved_text"] == "a\nX\nY\nc\n"
    assert r_union["resolved_conflicts"] == 1


def test_predict_patch_overlaps_conflict_and_near_miss() -> None:
    p_a = "diff --git a/app.py b/app.py\n@@ -10,5 +10,5 @@\n"
    p_b = "diff --git a/app.py b/app.py\n@@ -12,4 +12,4 @@\n"
    ov = predict_patch_overlaps(p_a, p_b)
    assert ov["conflict_risk"] == "high"
    assert ov["overlap_count"] == 1
    assert ov["overlaps"][0]["overlap_lines"] == 3

    p_c = "diff --git a/app.py b/app.py\n@@ -16,3 +16,3 @@\n"
    nm = predict_patch_overlaps(p_a, p_c, proximity_lines=2)
    assert nm["conflict_risk"] == "medium"
    assert nm["near_miss_count"] == 1


def test_plan_branch_merge_order() -> None:
    branches = [
        {"name": "feat-overlap-1", "patch": "diff --git a/core.py b/core.py\n@@ -10,10 +10,10 @@\n"},
        {"name": "feat-overlap-2", "patch": "diff --git a/core.py b/core.py\n@@ -15,10 +15,10 @@\n"},
        {"name": "feat-docs", "patch": "diff --git a/README.md b/README.md\n@@ -1,2 +1,2 @@\n"},
    ]
    plan = plan_branch_merge_order(branches)
    assert plan["recommended_order"][0] == "feat-docs"
    assert len(plan["high_risk_pairs"]) == 1


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        predict_patch_overlaps("a", "b", proximity_lines=-1)
    with pytest.raises(ValueError):
        plan_branch_merge_order([{"name": "only-one", "patch": ""}])
    with pytest.raises(ValueError):
        preview_conflict_resolution("text", strategy="invalid")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-patch-conflict-sim"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("three_way_merge", {"base": "x\n", "ours": "x\n", "theirs": "y\n"})
    assert out["clean_merge"] is True
    assert out["merged_text"] == "y\n"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
