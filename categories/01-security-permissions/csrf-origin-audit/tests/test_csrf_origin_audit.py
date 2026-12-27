"""Tests for csrf-origin-audit plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-csrf-origin-audit"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/csrf-origin-audit"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_audit_cookie_flags():
    good = handle_tool("audit_cookie_flags", {"cookies": [{"name": "sid", "samesite": "Lax", "secure": True, "httponly": True, "role": "session"}]})
    assert good["result"]["compliant"] is True

    bad = handle_tool("audit_cookie_flags", {"cookies": [{"name": "sid", "samesite": "None", "secure": False, "httponly": False, "role": "session"}]})
    assert bad["result"]["compliant"] is False
    assert bad["result"]["high_or_critical_count"] >= 2


def test_audit_csrf_token_strength():
    strong = handle_tool("audit_csrf_token", {"token": "9fA2kL7mQ4xR8vP1zW6c"})["result"]
    assert strong["strong"] is True

    weak = handle_tool("audit_csrf_token", {"token": "abc123"})["result"]
    assert weak["strong"] is False


def test_check_fetch_metadata():
    blocked = handle_tool("check_fetch_metadata", {"method": "POST", "sec_fetch_site": "cross-site", "origin": "https://evil.test", "allowed_origins": ["https://app.example.com"]})
    assert blocked["result"]["allowed"] is False

    null_orig = handle_tool("check_fetch_metadata", {"method": "POST", "origin": "null", "allowed_origins": ["https://app.example.com"]})
    assert null_orig["result"]["allowed"] is False

    allowed = handle_tool("check_fetch_metadata", {"method": "POST", "origin": "https://app.example.com", "sec_fetch_site": "same-origin", "allowed_origins": ["https://app.example.com"]})
    assert allowed["result"]["allowed"] is True


def test_simulate_csrf_request_allow_and_block():
    tok = "9fA2kL7mQ4xR8vP1zW6c"
    ok = handle_tool(
        "simulate_csrf_request",
        {
            "method": "POST",
            "origin": "https://app.example.com",
            "sec_fetch_site": "same-origin",
            "allowed_origins": ["https://app.example.com"],
            "header_token": tok,
            "cookie_token": tok,
        },
    )
    assert ok["result"]["verdict"] == "allow"

    mismatch = handle_tool(
        "simulate_csrf_request",
        {
            "method": "DELETE",
            "origin": "https://app.example.com",
            "sec_fetch_site": "same-origin",
            "allowed_origins": ["https://app.example.com"],
            "header_token": tok,
            "cookie_token": "other-token-value-1234",
        },
    )
    assert mismatch["result"]["verdict"] == "block"


def test_audit_endpoint_matrix():
    res = handle_tool(
        "audit_endpoint_matrix",
        {
            "endpoints": [
                {"path": "/api/items", "method": "GET", "auth": "cookie"},
                {"path": "/api/webhook", "method": "POST", "auth": "bearer_header"},
                {"path": "/api/transfer", "method": "POST", "auth": "cookie", "checks_origin": False, "checks_csrf_token": False},
            ]
        },
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    assert res["result"]["high_severity_count"] == 2


def test_safe_method_bypasses_csrf():
    res = handle_tool("simulate_csrf_request", {"method": "GET", "sec_fetch_site": "cross-site"})
    assert res["result"]["verdict"] == "allow"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_cookie_flags", {"cookies": "bad"})["ok"] is False
    assert handle_tool("audit_csrf_token", {"token": 123})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "audit_csrf_token", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "audit_csrf_token", "--args", '{"token":"9fA2kL7mQ4xR8vP1zW6c"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["strong"] is True
