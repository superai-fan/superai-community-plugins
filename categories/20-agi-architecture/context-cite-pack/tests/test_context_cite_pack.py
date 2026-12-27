"""Unit tests for context-cite-pack plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    dedup_overlapping_spans,
    handle_tool_call,
    pack_cited_context,
    resolve_citation_map,
    strip_boilerplate,
)
from src.context_cite_pack import main


def _passages() -> list[dict]:
    return [
        {"id": "p1", "title": "Policy Guide", "uri": "doc://policy", "score": 0.9, "text": "Accept Cookies\nZero trust checks run before every tool dispatch.\nCopyright 2026 Example"},
        {"id": "p2", "title": "Policy Mirror", "uri": "doc://mirror", "score": 0.6, "text": "Zero trust checks run before every tool dispatch today."},
        {"id": "p3", "title": "Memory Notes", "uri": "doc://mem", "score": 0.8, "text": "Ebbinghaus decay models retention across elapsed days."},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-context-cite-pack"
    assert {t["name"] for t in TOOL_SPEC} == {
        "pack_cited_context",
        "strip_boilerplate",
        "dedup_overlapping_spans",
        "resolve_citation_map",
    }


def test_strip_boilerplate():
    res = strip_boilerplate(_passages())
    assert res["removed_lines"] == 2
    assert "Cookies" not in res["passages"][0]["text"]
    assert "Copyright" not in res["passages"][0]["text"]


def test_dedup_overlapping_spans():
    cleaned = strip_boilerplate(_passages())["passages"]
    dedup = dedup_overlapping_spans(cleaned, overlap_threshold=0.7)
    assert dedup["kept_count"] == 2
    assert dedup["dropped_count"] == 1


def test_pack_cited_context_xml_and_markdown():
    xml_res = pack_cited_context(_passages(), max_tokens=200, id_style="sequential", fmt="xml")
    assert xml_res["packed_count"] == 2
    assert '<source id="c1"' in xml_res["context_text"]
    assert xml_res["overlap_dropped_count"] == 1

    md_res = pack_cited_context(_passages(), max_tokens=200, id_style="hash", fmt="markdown")
    assert "### [h_" in md_res["context_text"]


def test_pack_cited_context_budget_cap():
    res = pack_cited_context(_passages(), max_tokens=28)
    assert res["tokens_used"] <= 28
    assert res["budget_omitted_count"] >= 1


def test_resolve_citation_map():
    packed = pack_cited_context(_passages(), max_tokens=200)
    res = resolve_citation_map(["c1", "c99"], packed["citation_map"])
    assert res["resolved_count"] == 1
    assert res["missing_ids"] == ["c99"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        pack_cited_context([])
    res = handle_tool_call("strip_boilerplate", {"passages": _passages()})
    assert res["passage_count"] == 3


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"passages": _passages(), "max_tokens": 200})
    assert main(["--tool", "pack_cited_context", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["packed_count"] == 2
