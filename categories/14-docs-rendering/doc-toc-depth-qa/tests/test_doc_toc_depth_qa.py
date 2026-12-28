"""Unit tests for doc-toc-depth-qa plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.doc_toc_depth_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_doc_balance,
    detect_wall_of_text,
    handle_tool_call,
    main,
    render_balance_svg,
    render_structure_report,
)

BALANCED_DOC = """# System Spec

Concise executive overview of the platform architecture and goals.

## Background
Short balanced background covering context and constraints.

## Architecture
Clear architecture description covering major service boundaries.

## Verification
Compact testing strategy covering unit and integration checks.
"""

UNBALANCED_DOC = """# Mega Spec

## Empty Section

##### Deep Subsection
""" + ("word " * 140) + "\n"


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-toc-depth-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_doc_balance",
        "detect_wall_of_text",
        "render_balance_svg",
        "render_structure_report",
    }


def test_analyze_balanced_doc_scores_high() -> None:
    res = analyze_doc_balance(BALANCED_DOC)
    assert res["balance_score"] == 100.0
    assert res["section_count"] == 4
    assert res["max_level"] == 2
    assert res["warnings"] == []


def test_analyze_unbalanced_doc_flags_issues() -> None:
    res = analyze_doc_balance(UNBALANCED_DOC, max_depth=4, max_section_units=100)
    assert res["balance_score"] < 70.0
    assert res["wall_of_text_count"] == 1
    assert any("Empty section" in w for w in res["warnings"])
    assert any("Oversized section" in w for w in res["warnings"])
    assert any("nesting reaches H5" in w for w in res["warnings"])
    assert any("Missing executive summary" in w for w in res["warnings"])


def test_detect_wall_of_text_skips_code_fence() -> None:
    md = "```text\n" + ("code " * 150) + "\n```\n\nShort paragraph.\n"
    res = detect_wall_of_text(md, max_paragraph_units=50)
    assert res["wall_count"] == 0


def test_render_balance_svg_valid_and_escaped() -> None:
    out = render_balance_svg(BALANCED_DOC, title="Doc <Balance>", theme="dark")
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "Doc &lt;Balance&gt;" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_structure_report() -> None:
    rep = render_structure_report(UNBALANCED_DOC, title="Audit")
    assert "# Audit" in rep["markdown"]
    assert "## Warnings" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="max_depth"):
        analyze_doc_balance(BALANCED_DOC, max_depth=8)
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_balance_svg(BALANCED_DOC, theme="neon")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("analyze_doc_balance", {"markdown": BALANCED_DOC})
    assert res["balance_score"] == 100.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
