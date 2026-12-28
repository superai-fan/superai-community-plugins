"""Unit tests for prompt-cost-trimmer."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_prompt_bloat,
    compact_tool_schemas,
    compress_prompt,
    estimate_prompt_savings,
    handle_tool_call,
)
from src.prompt_cost_trimmer import main


SAMPLE_PROMPT = """Please note that you are a helpful billing assistant.   



Please note that you are a helpful billing assistant.
Please be sure to always respond in valid JSON format with concise explanations.
Make sure that you respond in valid JSON format with concise explanations for billing.

```json
{
    "currency": "USD",
    "include_tax": true,
    "breakdown": [
        "input_tokens",
        "output_tokens"
    ]
}
```
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-cost-trimmer"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_prompt_bloat",
        "compress_prompt",
        "compact_tool_schemas",
        "estimate_prompt_savings",
    }


def test_audit_detects_all_bloat_classes():
    big_schema = [
        {
            "name": "query_ledger",
            "title": "Query Ledger Tool",
            "description": "Fetch ledger records. " * 40,
            "examples": [{"account": "demo"}],
            "inputSchema": {"type": "object", "properties": {"id": {"type": "string", "title": "ID"}}},
        }
    ]
    report = audit_prompt_bloat(SAMPLE_PROMPT, tool_schemas=big_schema, schema_token_warn_threshold=100)
    assert report["whitespace_issues"]["multi_blank_blocks"] >= 1
    assert report["whitespace_issues"]["trailing_space_lines"] >= 1
    assert report["verbose_json_blocks"] == 1
    assert len(report["exact_duplicate_lines"]) == 1
    assert len(report["filler_phrases"]) >= 1
    assert len(report["oversized_schemas"]) == 1
    assert report["bloat_score"] > 30


def test_compress_lossless_preserves_meaning_and_minifies_json():
    res = compress_prompt(SAMPLE_PROMPT, mode="lossless", input_cost_per_1m=5.0)
    assert res["compressed_tokens"] < res["original_tokens"]
    assert res["tokens_saved"] > 0
    assert res["savings_pct"] > 0
    assert '"currency":"USD"' in res["compressed_prompt"]
    assert res["compressed_prompt"].count("billing assistant") == 1
    assert res["usd_saved_per_1k_calls"] > 0


def test_compress_lossy_strips_fillers_and_near_dupes():
    res = compress_prompt(SAMPLE_PROMPT, mode="lossy", similarity_threshold=0.65)
    assert "please note that" not in res["compressed_prompt"].lower()
    assert "please be sure to" not in res["compressed_prompt"].lower()
    assert any("filler" in a for a in res["actions_applied"])
    assert res["compressed_tokens"] <= compress_prompt(SAMPLE_PROMPT, mode="lossless")["compressed_tokens"]


def test_compress_max_tokens_clipping():
    res = compress_prompt(SAMPLE_PROMPT, mode="lossy", max_tokens=25)
    assert res["truncated_to_budget"] is True
    assert res["compressed_prompt"].endswith("...")
    assert res["compressed_tokens"] <= 30


def test_compact_tool_schemas_strips_titles_and_examples():
    schemas = [
        {
            "name": "list_invoices",
            "title": "List Invoices",
            "description": "Retrieve monthly invoices for a tenant account with full pagination metadata. " * 4,
            "examples": [{"limit": 50}],
            "inputSchema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "title": "Limit", "description": "Max items", "example": 20}
                },
                "required": ["limit"],
            },
        }
    ]
    res = compact_tool_schemas(schemas, max_description_chars=60)
    comp = res["compacted_schemas"][0]
    assert "title" not in comp
    assert "examples" not in comp
    assert len(comp["description"]) <= 60
    assert "example" not in comp["inputSchema"]["properties"]["limit"]
    assert res["tokens_saved"] > 0


def test_estimate_prompt_savings_and_dispatch():
    compressed = compress_prompt(SAMPLE_PROMPT, mode="lossy")["compressed_prompt"]
    res = handle_tool_call(
        "estimate_prompt_savings",
        {
            "original_prompt": SAMPLE_PROMPT,
            "compressed_prompt": compressed,
            "monthly_requests": 100_000,
            "input_cost_per_1m": 3.0,
            "cache_hit_ratio": 0.5,
            "cache_discount_rate": 0.5,
        },
    )
    assert res["effective_input_cost_per_1m"] == pytest.approx(2.25)
    assert res["monthly_savings_usd"] > 0
    assert res["annual_savings_usd"] == pytest.approx(res["monthly_savings_usd"] * 12.0, abs=0.01)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        compress_prompt("hello", mode="ultra")
    with pytest.raises(ValueError):
        compact_tool_schemas([], max_description_chars=4)
    with pytest.raises(ValueError):
        estimate_prompt_savings("a", "b", -1, 1.0)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["plugin_id"] == PLUGIN_ID
