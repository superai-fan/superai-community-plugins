"""Unit tests for prompt-compress-qa plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_compression,
    check_critical_invariants,
    compare_variants,
    handle_tool_call,
    suggest_safe_compress,
)
from src.prompt_compress_qa import main


def _orig() -> str:
    return 'Please make sure that you never return more than 5 items for {{query}}. Output strictly JSON with key "verdict".'


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-compress-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_compression",
        "check_critical_invariants",
        "compare_variants",
        "suggest_safe_compress",
    }


def test_audit_compression_safe_and_unsafe():
    safe = audit_compression(_orig(), 'Never return >5 items for {{query}}. JSON key "verdict".')
    assert safe["safe_to_ship"] is True
    assert safe["tokens_saved"] > 0

    unsafe = audit_compression(_orig(), "Return items quickly.")
    assert unsafe["safe_to_ship"] is False
    assert "never" in unsafe["missing"]["negations"]
    assert "5" in unsafe["missing"]["numbers"]
    assert "query" in unsafe["missing"]["variables"]


def test_check_critical_invariants():
    res = check_critical_invariants('Return JSON with "verdict" only.', ['"verdict"', "never"])
    assert res["all_preserved"] is False
    assert res["missing_invariants"] == ["never"]


def test_compare_variants_prefers_safe():
    res = compare_variants(
        _orig(),
        [
            {"id": "aggressive", "text": "Output JSON."},
            {"id": "safe", "text": 'Never exceed 5 items for {{query}}. Strictly JSON key "verdict".'},
        ],
    )
    assert res["recommended"] == "safe"


def test_suggest_safe_compress():
    res = suggest_safe_compress(_orig())
    assert res["audit"]["safe_to_ship"] is True
    assert "please" not in res["compressed"].lower()


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty"):
        audit_compression("   ", "ok")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_audit_zh_negation_drop():
    res = audit_compression("严禁输出超过3条摘要", "输出摘要")
    assert res["safe_to_ship"] is False
    assert "严禁" in res["missing"]["negations"]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"original": _orig()})
    assert main(["--tool", "suggest_safe_compress", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["audit"]["safe_to_ship"] is True
