"""Unit tests for agent-tool-graph plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_adapter_gaps,
    find_tool_chain,
    handle_tool_call,
    match_compatible_edges,
    render_dataflow_mermaid,
)
from src.agent_tool_graph import main


def _tools() -> list[dict]:
    return [
        {"name": "fetch_doc", "outputSchema": {"properties": {"text": {"type": "string"}, "count": {"type": "integer"}}}},
        {"name": "chunk_doc", "inputSchema": {"required": ["text"], "properties": {"text": {"type": "string"}}}, "outputSchema": {"properties": {"chunks": {"type": "array"}, "score": {"type": "number"}}}},
        {"name": "rank_chunks", "inputSchema": {"required": ["chunks"], "properties": {"chunks": {"type": "array"}}}, "outputSchema": {"properties": {"top_id": {"type": "string"}}}},
        {"name": "bad_sink", "inputSchema": {"required": ["count", "token"], "properties": {"count": {"type": "string"}, "token": {"type": "string"}}}},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-tool-graph"
    assert {t["name"] for t in TOOL_SPEC} == {
        "match_compatible_edges",
        "find_tool_chain",
        "find_adapter_gaps",
        "render_dataflow_mermaid",
    }


def test_match_compatible_edges():
    res = match_compatible_edges(_tools())
    pairs = {(e["source"], e["target"]) for e in res["edges"]}
    assert ("fetch_doc", "chunk_doc") in pairs
    assert ("chunk_doc", "rank_chunks") in pairs
    assert ("fetch_doc", "bad_sink") not in pairs


def test_find_tool_chain():
    chain = find_tool_chain(_tools(), "fetch_doc", "rank_chunks")
    assert chain["found"] is True
    assert chain["chain"] == ["fetch_doc", "chunk_doc", "rank_chunks"]
    assert chain["hop_count"] == 2

    miss = find_tool_chain(_tools(), "fetch_doc", "bad_sink")
    assert miss["found"] is False


def test_find_adapter_gaps():
    t = _tools()
    gap = find_adapter_gaps(t[0], t[3])
    assert gap["direct_compatible"] is False
    assert gap["needs_adapter"] is True
    assert "token" in gap["missing_required_fields"]
    assert gap["type_mismatches"][0]["field"] == "count"


def test_integer_widens_to_number():
    src = {"name": "a", "outputSchema": {"properties": {"v": {"type": "integer"}}}}
    dst = {"name": "b", "inputSchema": {"required": ["v"], "properties": {"v": {"type": "number"}}}}
    assert find_adapter_gaps(src, dst)["direct_compatible"] is True


def test_render_dataflow_mermaid():
    m = render_dataflow_mermaid(_tools(), direction="TD")
    assert m["mermaid"].startswith("flowchart TD")
    assert "fetch_doc" in m["mermaid"]
    assert m["edge_count"] == 2


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="must exist"):
        find_tool_chain(_tools(), "ghost", "chunk_doc")
    res = handle_tool_call("match_compatible_edges", {"tools": _tools()})
    assert res["edge_count"] == 2


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"tools": _tools(), "source_tool": "fetch_doc", "target_tool": "rank_chunks"})
    assert main(["--tool", "find_tool_chain", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["found"] is True
