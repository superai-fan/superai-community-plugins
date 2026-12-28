"""Tests for http-auth-parser plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import http_auth_parser as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-http-auth-parser"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_authorization_redacts_credential() -> None:
    sample = "Bearer demo_value_99887766"
    parsed = mod.parse_authorization(sample)
    assert parsed["scheme"] == "Bearer"
    assert parsed["token68_valid"] is True
    assert "99887766" not in parsed["credential_redacted"]


def test_parse_www_authenticate_multi_challenge() -> None:
    hdr = 'WWW-Authenticate: Bearer realm="api, main", error="invalid_scope", Basic realm="admin", charset="UTF-8"'
    parsed = mod.parse_www_authenticate(hdr)
    assert parsed["challenge_count"] == 2
    assert parsed["challenges"][0]["scheme"] == "Bearer"
    assert parsed["challenges"][0]["params"]["realm"] == "api, main"
    assert parsed["challenges"][1]["scheme"] == "Basic"
    assert parsed["challenges"][1]["params"]["charset"] == "UTF-8"


def test_audit_auth_headers_weaknesses() -> None:
    rep = mod.audit_auth_headers(
        authorization="Basic dXNlcjpkZW1v",
        www_authenticate='Digest realm="old", algorithm="MD5"',
        request_url="http://example.com/api",
    )
    codes = {f["code"] for f in rep["findings"]}
    assert {"basic_over_http", "digest_weak_md5", "digest_missing_nonce"}.issubset(codes)
    assert rep["score"] < 50


def test_audit_auth_headers_clean_bearer() -> None:
    rep = mod.audit_auth_headers(
        authorization="Bearer demo_sample_value",
        www_authenticate='Bearer realm="api.example.com", scope="read"',
        request_url="https://api.example.com/v1",
    )
    assert rep["score"] == 100
    assert rep["grade"] == "A"


def test_build_www_authenticate() -> None:
    built = mod.build_www_authenticate("Bearer", {"realm": "api", "error": "invalid_request"})
    assert built["audit"]["score"] == 100
    assert 'realm="api"' in built["header"]


def test_compare_auth_schemes() -> None:
    cmp = mod.compare_auth_schemes("Basic", "Bearer")
    assert "supports_scopes" in cmp["differing_properties"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_authorization", {"header": "BadNoSpace"})["ok"] is False
    assert mod.handle_tool("audit_auth_headers", {})["ok"] is False
    assert mod.handle_tool("compare_auth_schemes", {"scheme_a": "Basic", "scheme_b": "Unknown"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"scheme": "Bearer", "params": {"realm": "demo"}})
    assert mod.main(["--tool", "build_www_authenticate", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "Bearer" in out["result"]["header"]
