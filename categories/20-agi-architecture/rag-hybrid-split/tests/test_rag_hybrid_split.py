"""Unit tests for rag-hybrid-split plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_hierarchy,
    expand_child_hits,
    handle_tool_call,
    render_index_outline,
    split_hierarchical,
)
from src.rag_hybrid_split import main


def _doc() -> str:
    return (
        "# System Guide\n"
        "Zero trust rules govern every plugin call. Outputs remain strictly deterministic.\n"
        "## Memory Layer\n"
        "Ebbinghaus curves track decay over elapsed days. Spaced repetition boosts stability.\n"
        "Consolidation merges related episodic records into semantic summaries.\n"
    )


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rag-hybrid-split"
    assert {t["name"] for t in TOOL_SPEC} == {
        "split_hierarchical",
        "expand_child_hits",
        "audit_hierarchy",
        "render_index_outline",
    }


def test_split_hierarchical_builds_linked_hierarchy():
    idx = split_hierarchical(_doc(), parent_tokens=80, child_tokens=18, doc_id="g")
    assert idx["parent_count"] == 2
    assert idx["child_count"] >= 4
    mem_child = next(c for c in idx["children"] if "Ebbinghaus" in c["text"])
    assert mem_child["heading_path"] == ["System Guide", "Memory Layer"]


def test_expand_child_hits_deduplicates_parent():
    idx = split_hierarchical(_doc(), parent_tokens=80, child_tokens=14, doc_id="g")
    p2_children = idx["parents"][1]["child_ids"]
    exp = expand_child_hits(idx, p2_children + ["missing_c"])
    assert exp["expanded_parent_count"] == 1
    assert exp["missing_child_ids"] == ["missing_c"]


def test_audit_hierarchy_clean_and_dangling():
    idx = split_hierarchical(_doc(), parent_tokens=80, child_tokens=20)
    assert audit_hierarchy(idx)["valid"] is True
    bad = {"parents": [], "children": [{"id": "c1", "parent_id": "ghost", "char_start": 10, "char_end": 5}]}
    aud = audit_hierarchy(bad)
    assert aud["valid"] is False
    codes = {i["code"] for i in aud["issues"]}
    assert "DANGLING_CHILD" in codes
    assert "INVALID_OFFSET" in codes


def test_render_index_outline():
    idx = split_hierarchical(_doc(), parent_tokens=80, child_tokens=20, doc_id="guide")
    out = render_index_outline(idx)
    assert "## Index Outline: `guide`" in out["markdown"]
    assert "System Guide > Memory Layer" in out["markdown"]


def test_expand_respects_max_tokens():
    idx = split_hierarchical(_doc(), parent_tokens=80, child_tokens=20)
    first_c = [idx["parents"][0]["child_ids"][0], idx["parents"][1]["child_ids"][0]]
    exp = expand_child_hits(idx, first_c, max_tokens=idx["parents"][0]["tokens"])
    assert exp["expanded_parent_count"] == 1
    assert len(exp["omitted_parent_ids"]) == 1


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="child_tokens"):
        split_hierarchical("hi", parent_tokens=10, child_tokens=20)
    res = handle_tool_call("split_hierarchical", {"text": _doc()})
    assert res["parent_count"] == 2


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"text": _doc(), "doc_id": "cli_doc"})
    assert main(["--tool", "split_hierarchical", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["doc_id"] == "cli_doc"
