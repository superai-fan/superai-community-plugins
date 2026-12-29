"""Unit tests for theme-alias-lint."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_layer_summary,
    find_unused_primitives,
    handle_tool_call,
    lint_token_layers,
    main,
    trace_alias_chain,
)


CLEAN_TREE = {
    "primitive": {
        "blue-600": {"$value": "#2563eb"},
        "slate-900": {"$value": "#0f172a"},
    },
    "semantic": {
        "accent": {"$value": "{primitive.blue-600}"},
        "ink": {"$value": "{primitive.slate-900}"},
    },
    "component": {
        "button-bg": {"$value": "{semantic.accent}"},
        "card-text": {"$value": "{semantic.ink}"},
    },
}

BAD_TREE = {
    "primitive": {
        "blue-600": "#2563eb",
        "unused-red": "#ef4444",
        "inverted": "{semantic.accent}",
    },
    "semantic": {
        "accent": "{primitive.blue-600}",
        "raw-sem": "#ffffff",
        "loop-a": "{semantic.loop-b}",
        "loop-b": "{semantic.loop-a}",
    },
    "component": {
        "skip-tier": "{primitive.blue-600}",
        "raw-comp": "12px",
        "broken": "{semantic.missing}",
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-alias-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_token_layers",
        "trace_alias_chain",
        "find_unused_primitives",
        "build_layer_summary",
    }


def test_lint_clean_tree_scores_100() -> None:
    report = lint_token_layers(CLEAN_TREE)
    assert report["passed"] is True
    assert report["score"] == 100
    assert report["findings"] == []


def test_lint_bad_tree_flags_all_violations() -> None:
    report = lint_token_layers(BAD_TREE)
    codes = {f["code"] for f in report["findings"]}
    assert report["passed"] is False
    assert "circular_alias" in codes
    assert "broken_alias" in codes
    assert "inverted_tier_ref" in codes
    assert "component_skips_semantic" in codes
    assert "raw_literal_in_component" in codes
    assert "raw_literal_in_semantic" in codes
    assert "unused_primitive" in codes


def test_trace_alias_chain_ok_cycle_and_broken() -> None:
    ok = trace_alias_chain(CLEAN_TREE, "component.button-bg")
    assert ok["resolved"] is True
    assert ok["final_value"] == "#2563eb"
    assert ok["tier_chain"] == ["component", "semantic", "primitive"]
    cyc = trace_alias_chain(BAD_TREE, "semantic.loop-a")
    assert cyc["status"] == "circular_alias"
    brk = trace_alias_chain(BAD_TREE, "component.broken")
    assert brk["status"] == "broken_alias"


def test_find_unused_primitives() -> None:
    res = find_unused_primitives(BAD_TREE)
    assert "primitive.unused-red" in res["unused_primitives"]
    assert "primitive.blue-600" not in res["unused_primitives"]


def test_build_layer_summary_mermaid() -> None:
    summary = build_layer_summary(CLEAN_TREE)
    assert summary["total_tokens"] == 6
    assert summary["tier_counts"]["primitive"] == 2
    assert summary["tier_counts"]["semantic"] == 2
    assert summary["tier_counts"]["component"] == 2
    assert "flowchart LR" in summary["mermaid"]
    assert "component" in summary["mermaid"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("lint_token_layers", {"tokens": CLEAN_TREE})
    assert res["passed"] is True
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_layer_summary", "--args", json.dumps({"tokens": CLEAN_TREE})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total_tokens"] == 6


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        lint_token_layers({})
    with pytest.raises(ValueError):
        trace_alias_chain(CLEAN_TREE, "component.nonexistent")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
