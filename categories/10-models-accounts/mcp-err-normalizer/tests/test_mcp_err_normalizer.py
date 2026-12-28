"""Tests for superai-mcp-err-normalizer."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == PLUGIN_ID == "superai-mcp-err-normalizer"
    assert manifest["slug"] == "mcp-err-normalizer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["version"] == "1.0.0"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/mcp-err-normalizer"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_normalize_standard_and_mcp_codes() -> None:
    res = handle_tool(
        "normalize_error",
        {"error": {"code": -32602, "message": "Missing required field: path"}},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["canonical_name"] == "INVALID_PARAMS"
    assert body["code_space"] == "jsonrpc_standard"
    assert body["retryable"] is False
    assert body["backoff_schedule_ms"] == []

    res2 = handle_tool(
        "normalize_error",
        {
            "error": {
                "jsonrpc": "2.0",
                "id": "call-7",
                "error": {"code": -32004, "message": "Too many calls", "data": {"retry_after": 3}},
            }
        },
    )
    assert res2["ok"] is True
    body2 = res2["result"]
    assert body2["canonical_name"] == "RATE_LIMITED"
    assert body2["retryable"] is True
    assert body2["retry_after_ms"] == 3000
    assert body2["backoff_ms"] == 3000
    assert body2["backoff_schedule_ms"] == [3000, 6000, 12000, 24000]
    assert body2["envelope_id"] == "call-7"


def test_normalize_message_override_and_idempotency_gate() -> None:
    res = handle_tool(
        "normalize_error",
        {"code": -32603, "message": "Access denied for scope read:docs"},
    )
    assert res["ok"] is True
    assert res["result"]["category"] == "auth"
    assert res["result"]["retryable"] is False
    assert res["result"]["inferred_from_message"] is True

    res_non_idem = handle_tool(
        "normalize_error",
        {"code": -32001, "message": "Operation timed out", "is_idempotent": False},
    )
    assert res_non_idem["ok"] is True
    assert res_non_idem["result"]["retryable"] is False
    assert res_non_idem["result"]["retry_blocked_by_idempotency"] is True


def test_normalize_custom_and_http_like_codes() -> None:
    res_429 = handle_tool("normalize_error", {"code": 429, "message": "Quota exceeded"})
    assert res_429["ok"] is True
    assert res_429["result"]["code_space"] == "http_like_custom"
    assert res_429["result"]["retryable"] is True
    assert res_429["result"]["category"] == "rate_limit"

    res_custom = handle_tool(
        "normalize_error",
        {"code": 1001, "message": "Upstream temporarily unavailable, retry_after=2.5"},
    )
    assert res_custom["ok"] is True
    assert res_custom["result"]["canonical_name"] == "APP_ERROR_1001"
    assert res_custom["result"]["retryable"] is True
    assert res_custom["result"]["retry_after_ms"] == 2500
    assert res_custom["result"]["backoff_ms"] == 2500


def test_validate_error_envelope_valid_and_invalid() -> None:
    valid_res = handle_tool(
        "validate_error_envelope",
        {
            "envelope": {
                "jsonrpc": "2.0",
                "id": 1,
                "error": {"code": -32601, "message": "Method not found"},
            }
        },
    )
    assert valid_res["ok"] is True
    assert valid_res["result"]["valid"] is True
    assert valid_res["result"]["issues"] == []
    assert valid_res["result"]["normalized"]["canonical_name"] == "METHOD_NOT_FOUND"

    bad_res = handle_tool(
        "validate_error_envelope",
        {
            "envelope": {
                "jsonrpc": "1.0",
                "id": True,
                "result": {"ok": True},
                "error": {"code": -32050, "message": "", "extra": 1},
            },
            "strict_codes": True,
        },
    )
    assert bad_res["ok"] is True
    body = bad_res["result"]
    assert body["valid"] is False
    assert len(body["issues"]) >= 4
    assert any("strict" not in w.lower() and "-32050" in w for w in body["warnings"])
    assert any("extra" in w for w in body["warnings"])


def test_batch_classify_errors_storm_and_invalid() -> None:
    res = handle_tool(
        "batch_classify_errors",
        {
            "errors": [
                {"code": -32001, "message": "Timed out"},
                {"code": -32006, "message": "Server overloaded"},
                {"code": -32004, "message": "Rate limit hit"},
                {"code": -32602, "message": "Missing key"},
                {"message": "missing code"},
            ]
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["total_input"] == 5
    assert body["classified_count"] == 4
    assert body["invalid_count"] == 1
    assert body["retryable_count"] == 3
    assert body["retry_storm_risk"] == "high"
    assert body["circuit_breaker_action"] == "open_short_circuit"
    assert body["max_severity"] == "critical"
    assert len(body["priority_remediation"]) >= 2


def test_list_error_codes_filters() -> None:
    all_res = handle_tool("list_error_codes", {})
    assert all_res["ok"] is True
    assert all_res["result"]["count"] >= 10

    retry_res = handle_tool("list_error_codes", {"retryable": True})
    assert retry_res["ok"] is True
    assert retry_res["result"]["count"] >= 4
    assert all(item["retryable"] is True for item in retry_res["result"]["codes"])

    query_res = handle_tool("list_error_codes", {"category": "protocol", "query": "parse"})
    assert query_res["ok"] is True
    assert [item["code"] for item in query_res["result"]["codes"]] == [-32700]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("no_such_tool", {})["ok"] is False
    assert handle_tool("normalize_error", {})["ok"] is False
    assert handle_tool("batch_classify_errors", {"errors": []})["ok"] is False
    assert handle_tool("normalize_error", {"code": True})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(
        [
            "--tool",
            "normalize_error",
            "--args",
            json.dumps({"code": -32700, "message": "Parse error"}),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["canonical_name"] == "PARSE_ERROR"

    assert main(["--tool", "normalize_error", "--args", "{bad"]) == 1
    bad_json = json.loads(capsys.readouterr().out)
    assert bad_json["ok"] is False
