"""Unit tests for mermaid-lint-fix plugin."""

from __future__ import annotations

import json

import pytest

from src.mermaid_lint_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_mermaid_graph,
    autofix_mermaid,
    extract_and_lint_markdown,
    handle_tool_call,
    lint_mermaid,
    main,
)

GOOD_FLOW = """flowchart LR
  A["Start (Init)"] --> B["Process"]
  B --> C["Finish"]
"""

BAD_FLOW = """flowchart TD
  subgraph Main
    A[Start (v1)<br>Now] --> end[Stop]
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mermaid-lint-fix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_mermaid",
        "autofix_mermaid",
        "analyze_mermaid_graph",
        "extract_and_lint_markdown",
    }


def test_lint_mermaid_valid_flowchart() -> None:
    res = lint_mermaid(GOOD_FLOW)
    assert res["valid"] is True
    assert res["diagram_type"] == "flowchart"
    assert res["issue_count"] == 0


def test_lint_mermaid_catches_errors_and_warnings() -> None:
    res = lint_mermaid(BAD_FLOW)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "UNQUOTED_SPECIAL_CHARS" in codes
    assert "HTML_TAG_IN_LABEL" in codes
    assert "RESERVED_NODE_ID" in codes
    assert "UNCLOSED_BLOCK" in codes


def test_lint_mermaid_sequence_and_er() -> None:
    seq = "sequenceDiagram\n  alt ok\n    A->>B: hi\n  end"
    assert lint_mermaid(seq)["valid"] is True

    er = "erDiagram\n  USER {\n    int id\n  }"
    assert lint_mermaid(er)["valid"] is True


def test_autofix_mermaid_repairs_bad_flow() -> None:
    fixed = autofix_mermaid(BAD_FLOW)
    assert fixed["valid_after_fix"] is True
    assert fixed["changed"] is True
    assert 'A["Start (v1) Now"]' in fixed["diagram"]
    assert "end_node[Stop]" in fixed["diagram"]
    assert fixed["diagram"].strip().endswith("end")


def test_analyze_mermaid_graph_cycle_and_metrics() -> None:
    cyclic = "flowchart LR\n  A[Start] --> B[Step]\n  B --> A"
    res = analyze_mermaid_graph(cyclic)
    assert res["node_count"] == 2
    assert res["edge_count"] == 2
    assert res["has_cycle"] is True
    assert res["roots"] == []


def test_extract_and_lint_markdown_blocks() -> None:
    md = "# Doc\n```mermaid\n" + GOOD_FLOW + "```\nText\n```mermaid\n" + BAD_FLOW + "```"
    out = extract_and_lint_markdown(md)
    assert out["block_count"] == 2
    assert out["all_valid"] is False
    assert out["invalid_count"] == 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("lint_mermaid", {"diagram": GOOD_FLOW})
    assert out["valid"] is True
