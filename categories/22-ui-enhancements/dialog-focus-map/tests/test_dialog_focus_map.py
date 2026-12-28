"""Unit tests for superai-dialog-focus-map."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_page_structure,
    extract_heading_outline,
    extract_landmark_tree,
    handle_tool_call,
    render_outline_mermaid,
)
from src.dialog_focus_map import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-dialog-focus-map"
    assert [t["name"] for t in TOOL_SPEC] == [
        "extract_heading_outline",
        "extract_landmark_tree",
        "audit_page_structure",
        "render_outline_mermaid",
    ]


def test_extract_heading_outline_valid_nested() -> None:
    markup = "<h1>Title</h1><h2>Part A</h2><h3>Detail</h3><h2>Part B</h2>"
    res = extract_heading_outline(markup)
    assert res["h1_count"] == 1
    assert res["issue_count"] == 0
    assert len(res["outline"][0]["children"]) == 2


def test_extract_heading_outline_flags_skipped_and_empty() -> None:
    markup = "<h1>One</h1><h1>Two</h1><h4>Jump</h4><h2></h2>"
    res = extract_heading_outline(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert {"multiple-h1", "skipped-heading-level", "empty-heading"} <= rules


def test_extract_landmark_tree_duplicate_unlabeled() -> None:
    markup = '<nav></nav><nav aria-label="Footer"></nav><main><h1>App</h1></main>'
    res = extract_landmark_tree(markup)
    assert res["role_counts"]["navigation"] == 2
    assert any(i["rule"] == "duplicate-unlabeled-landmark" for i in res["issues"])


def test_extract_landmark_multiple_main() -> None:
    res = extract_landmark_tree("<main>A</main><main>B</main>")
    assert any(i["rule"] == "multiple-main-landmarks" for i in res["issues"])


def test_audit_page_structure_clean() -> None:
    markup = '<header></header><nav aria-label="Primary"></nav><main><h1>Docs</h1><h2>API</h2></main><footer></footer>'
    res = audit_page_structure(markup)
    assert res["passed"] is True
    assert res["score"] == 100


def test_render_outline_mermaid() -> None:
    res = render_outline_mermaid('<main><h1>Home</h1><h2>Features</h2></main>')
    m = res["mermaid"]
    assert m.startswith("flowchart TD")
    assert 'lm_1["main"]' in m
    assert 'h_1(["h1: Home"])' in m


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_page_structure", {"html": "<main><h1>Hi</h1></main>"})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="non-empty"):
        extract_heading_outline("   ")
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
