"""Unit tests for md-footnotes-to-end plugin."""

from __future__ import annotations

import json

import pytest

from src.md_footnotes_to_end import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_citations,
    endnotes_to_inline,
    format_bibliography,
    handle_tool_call,
    inline_to_endnotes,
    main,
)

BIB_ENTRIES = [
    {
        "id": "z1",
        "authors": ["Zhang, Wei"],
        "title": "Deterministic Layout Engines",
        "venue": "Journal of Docs",
        "year": 2025,
        "url": "https://papers.example.com/layout",
    },
    {
        "id": "a1",
        "authors": ["Adams, Jane", "Lee, Kai"],
        "title": "Accessible Technical Specs",
        "venue": "Conf on Markup",
        "year": 2026,
    },
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-md-footnotes-to-end"
    assert {t["name"] for t in TOOL_SPEC} == {
        "inline_to_endnotes",
        "endnotes_to_inline",
        "format_bibliography",
        "audit_citations",
    }


def test_inline_to_endnotes_skips_code_fence() -> None:
    md = "Fact one^[First source].\n\n```md\nSkip^[Not a note].\n```\n\nFact two^[Second source].\n"
    res = inline_to_endnotes(md, prefix="fn-")
    assert res["converted_count"] == 2
    assert "Fact one[^fn-1]." in res["markdown"]
    assert "Skip^[Not a note]." in res["markdown"]
    assert "[^fn-2]: Second source" in res["markdown"]


def test_endnotes_to_inline_preserves_multi_use() -> None:
    md = "One[^a] and two[^b] and again[^b].\n\n[^a]: Single note.\n[^b]: Shared note.\n"
    res = endnotes_to_inline(md)
    assert res["inlined_count"] == 1
    assert res["preserved_multi_use"] == ["b"]
    assert "One^[Single note.]" in res["markdown"]
    assert "[^b]: Shared note." in res["markdown"]


def test_format_bibliography_ieee() -> None:
    res = format_bibliography(BIB_ENTRIES, style="ieee")
    assert res["style"] == "ieee"
    assert res["entry_count"] == 2
    assert res["citation_keys"] == ["[1]", "[2]"]
    assert '[1] Zhang, Wei, "Deterministic Layout Engines,"' in res["markdown"]


def test_format_bibliography_apa_sorted() -> None:
    res = format_bibliography(BIB_ENTRIES, style="apa")
    assert res["markdown"].index("Adams, Jane") < res["markdown"].index("Zhang, Wei")
    assert "(Adams, 2026)" in res["citation_keys"]


def test_audit_citations_catches_errors() -> None:
    md = "Ref[^ok] and ref[^missing].\n\n[^ok]: Good.\n[^ok]: Dup.\n[^orphan]: Unused.\n"
    res = audit_citations(md)
    assert res["valid"] is False
    assert res["undefined_refs"] == ["missing"]
    assert res["unused_defs"] == ["orphan"]
    assert res["duplicate_defs"] == ["ok"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="Unsupported style"):
        format_bibliography(BIB_ENTRIES, style="chicago")
    with pytest.raises(ValueError, match="missing title"):
        format_bibliography([{"authors": ["A"]}])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("inline_to_endnotes", {"markdown": "Hi^[Note]."})
    assert out["converted_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
