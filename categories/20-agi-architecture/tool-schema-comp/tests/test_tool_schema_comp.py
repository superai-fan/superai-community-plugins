"""Unit tests for tool-schema-comp plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compress_catalog,
    handle_tool_call,
    measure_footprint,
    recommend_trim_targets,
    verify_contract_parity,
)
from src.tool_schema_comp import main


def _catalog() -> list[dict]:
    return [
        {
            "name": "query_docs",
            "description": "Search indexed enterprise documentation across multiple collections. This tool supports filtering and pagination options for precise lookups.",
            "inputSchema": {
                "$comment": "internal schema v2",
                "title": "QueryDocsInput",
                "type": "object",
                "required": ["query"],
                "properties": {
                    "query": {"type": "string", "title": "Query", "examples": ["alpha"], "description": "The full-text search query phrase supplied by the caller for lookup."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "description": "Maximum number of matched document entries returned per call."},
                },
            },
        },
        {
            "name": "ping",
            "description": "Return service health status.",
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-tool-schema-comp"
    assert {t["name"] for t in TOOL_SPEC} == {
        "measure_footprint",
        "compress_catalog",
        "verify_contract_parity",
        "recommend_trim_targets",
    }


def test_measure_footprint():
    fp = measure_footprint(_catalog())
    assert fp["tool_count"] == 2
    assert fp["tools"][0]["name"] == "query_docs"
    assert fp["tools"][0]["non_contract_keys"] >= 4


def test_compress_catalog_saves_tokens_and_preserves_contract():
    res = compress_catalog(_catalog(), max_desc_chars=70, max_prop_desc_chars=40)
    assert res["tokens_saved"] > 0
    assert res["savings_ratio"] > 0.2
    assert res["contract_parity_ok"] is True


def test_verify_contract_parity_detects_drift():
    orig = _catalog()
    tampered = json.loads(json.dumps(orig))
    tampered[0]["inputSchema"]["required"] = []
    res = verify_contract_parity(orig, tampered)
    assert res["parity_ok"] is False


def test_recommend_trim_targets():
    rec = recommend_trim_targets(_catalog(), target_budget_tokens=60)
    assert rec["within_budget"] is False
    assert rec["max_lossless_savings"] > 0
    assert rec["targets"][0]["name"] == "query_docs"


def test_drop_prop_descriptions_option():
    res = compress_catalog(_catalog(), drop_prop_descriptions=True)
    assert "description" not in res["compressed_tools"][0]["inputSchema"]["properties"]["query"]
    assert res["contract_parity_ok"] is True


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        measure_footprint([])
    res = handle_tool_call("measure_footprint", {"tools": _catalog()})
    assert res["total_tokens"] > 0


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"tools": _catalog()})
    assert main(["--tool", "compress_catalog", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["contract_parity_ok"] is True
