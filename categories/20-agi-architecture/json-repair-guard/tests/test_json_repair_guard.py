"""Unit tests for json-repair-guard plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    diagnose_json_errors,
    extract_json_blocks,
    handle_tool_call,
    repair_and_validate,
    repair_json,
)
from src.json_repair_guard import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-json-repair-guard"
    assert {t["name"] for t in TOOL_SPEC} == {
        "repair_json",
        "repair_and_validate",
        "extract_json_blocks",
        "diagnose_json_errors",
    }


def test_repair_json_fenced_comments_single_quotes_and_python_literals():
    raw = "Here is the output:\n```json\n{\n  // comment\n  name: 'alpha',\n  ok: True,\n  missing: None,\n  items: [1, 2, ],\n}\n```\nHope this helps!"
    res = repair_json(raw)
    assert res["success"] is True
    assert res["repaired"] is True
    assert res["value"] == {"name": "alpha", "ok": True, "missing": None, "items": [1, 2]}
    assert "stripped_markdown_fence" in res["actions"]
    assert "removed_comments" in res["actions"]
    assert "removed_trailing_commas" in res["actions"]


def test_repair_json_truncated_delimiters_and_clean_input():
    trunc = '{"status": "ok", "values": [1, 2, 3'
    res = repair_json(trunc)
    assert res["success"] is True
    assert res["value"] == {"status": "ok", "values": [1, 2, 3]}

    clean = repair_json('{"a": 1}')
    assert clean["repaired"] is False
    assert clean["actions"] == []


def test_repair_and_validate_with_coercion():
    schema = {
        "type": "object",
        "required": ["count", "active"],
        "properties": {
            "count": {"type": "integer", "minimum": 1},
            "active": {"type": "boolean"},
            "score": {"type": "number"},
        },
        "additionalProperties": False,
    }
    raw = "{count: '42', active: 'true', score: '0.85',}"
    res = repair_and_validate(raw, schema, coerce_types=True)
    assert res["success"] is True
    assert res["valid"] is True
    assert res["value"] == {"count": 42, "active": True, "score": 0.85}
    assert len(res["coercions"]) == 3

    no_coerce = repair_and_validate(raw, schema, coerce_types=False)
    assert no_coerce["valid"] is False
    assert len(no_coerce["errors"]) == 3


def test_extract_json_blocks_fenced_and_inline():
    md = "First:\n```json\n{\"a\": 1,}\n```\nSecond:\n```json\n[1, 2, 3]\n```"
    res = extract_json_blocks(md)
    assert res["block_count"] == 2
    assert res["blocks"][0]["value"] == {"a": 1}
    assert res["blocks"][1]["value"] == [1, 2, 3]

    inline = "Result is {ok: True} and details [1, 2]."
    res_in = extract_json_blocks(inline)
    assert res_in["block_count"] == 2


def test_diagnose_json_errors():
    diag_ok = diagnose_json_errors('{"ok": true}')
    assert diag_ok["valid"] is True
    diag_bad = diagnose_json_errors("```json\n{a: True, // c\n b: [1,}\n```")
    assert diag_bad["valid"] is False
    assert "markdown_code_fence" in diag_bad["defects"]
    assert "comments_present" in diag_bad["defects"]
    assert "python_literals" in diag_bad["defects"]
    assert "unbalanced_delimiters" in diag_bad["defects"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        repair_json("   ")
    res = handle_tool_call("repair_json", {"raw": "{x: 1,}"})
    assert res["value"] == {"x": 1}


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"raw": "{ok: True,}"})
    assert main(["--tool", "repair_json", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["value"] == {"ok": True}
