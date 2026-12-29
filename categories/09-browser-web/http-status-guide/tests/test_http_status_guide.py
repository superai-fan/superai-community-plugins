"""Tests for http-status-guide plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import http_status_guide as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-http-status-guide"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_explain_status_code() -> None:
    info = mod.explain_status_code(429)
    assert info["class"] == "4xx"
    assert info["retryable"] is True
    assert "Retry-After" in info["recommended_headers"]


def test_validate_response_spec_flags_errors_and_warnings() -> None:
    bad_204 = mod.validate_response_spec("DELETE", 204, body={"ok": True})
    assert bad_204["verdict"] == "invalid"
    assert any(f["code"] == "forbidden_body" for f in bad_204["findings"])

    bad_405 = mod.validate_response_spec("PUT", 405, headers={})
    assert any(f["code"] == "missing_required_header" for f in bad_405["findings"])

    bad_200 = mod.validate_response_spec("GET", 200, headers={"Content-Type": "application/json"}, body={"error": "boom"})
    assert any(f["code"] == "error_in_200_body" for f in bad_200["findings"])


def test_validate_response_spec_clean() -> None:
    ok = mod.validate_response_spec(
        "POST",
        201,
        headers={"Location": "https://api.example.com/items/1", "Content-Type": "application/json"},
        body={"id": 1},
    )
    assert ok["verdict"] == "valid"
    assert ok["score"] == 100


def test_audit_api_endpoint_matrix_envelope_consistency() -> None:
    res = mod.audit_api_endpoint_matrix([
        {
            "method": "GET",
            "path": "/items",
            "responses": [
                {"status": 200, "headers": {"Content-Type": "application/json"}, "body": []},
                {"status": 404, "headers": {"Content-Type": "application/json"}, "body": {"code": "nf", "message": "missing"}},
            ],
        },
        {
            "method": "POST",
            "path": "/items",
            "responses": [
                {"status": 422, "headers": {"Content-Type": "application/json"}, "body": {"detail": "invalid"}},
            ],
        },
    ])
    assert res["error_envelope_consistent"] is False
    assert len(res["error_envelope_shapes"]) == 2


def test_suggest_status_code() -> None:
    assert mod.suggest_status_code("rate_limited")["status"] == 429
    assert mod.suggest_status_code("validation_failed")["status"] == 422


def test_compare_status_codes() -> None:
    cmp = mod.compare_status_codes(401, 403)
    assert "required_headers" in cmp["differing_fields"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("explain_status_code", {"status": 999})["ok"] is False
    assert mod.handle_tool("suggest_status_code", {"scenario": "nope"})["ok"] is False
    assert mod.handle_tool("audit_api_endpoint_matrix", {"endpoints": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"status": 204})
    assert mod.main(["--tool", "explain_status_code", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["allows_body"] is False
