"""Tests for csp-cors-hardener plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import csp_cors_hardener as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-csp-cors-hardener"
    assert manifest["slug"] == "csp-cors-hardener"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_csp_directives_duplicates_and_fallbacks() -> None:
    raw = "default-src 'self'; img-src 'self' https://cdn.example.com; default-src *; x-custom 'none'"
    parsed = mod.parse_csp(raw)
    assert parsed["directive_count"] == 3
    assert parsed["duplicates"] == ["default-src"]
    assert parsed["unknown_directives"] == ["x-custom"]
    assert parsed["effective"]["script-src"] == ["'self'"]
    assert parsed["effective"]["img-src"] == ["'self'", "https://cdn.example.com"]


def test_analyze_headers_weak_policy_scores_low() -> None:
    bad = {
        "Content-Security-Policy": "default-src *; script-src 'unsafe-inline' 'unsafe-eval' *",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Credentials": "true",
    }
    res = mod.analyze_headers(bad)
    assert res["score"] < 40
    assert res["grade"] == "F"
    assert res["risk_breakdown"]["xss"] > 0
    assert res["risk_breakdown"]["cors"] >= 40
    ids = {f["id"] for f in res["findings"]}
    assert "CORS-WILDCARD-CREDS" in ids
    assert "CLICKJACK-MISSING" in ids
    assert "MIME-NOSNIFF-MISSING" in ids


def test_analyze_headers_nonce_mitigates_unsafe_inline() -> None:
    headers = {
        "Content-Security-Policy": "default-src 'self'; script-src 'unsafe-inline' 'nonce-AbCdEf123456'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "camera=()",
    }
    res = mod.analyze_headers(headers)
    ids = {f["id"] for f in res["findings"]}
    assert "CSP-SCRIPT-UNSAFE-INLINE" not in ids
    assert res["score"] >= 95
    assert res["grade"] == "A+"


def test_check_cors_reflected_null_and_exposed_headers() -> None:
    res = mod.check_cors(
        {
            "Access-Control-Allow-Origin": "https://evil.test",
            "Access-Control-Expose-Headers": "X-Auth-Token, X-Request-Id",
            "Access-Control-Max-Age": "999999",
        },
        request_origin="https://evil.test",
        trusted_origins=["https://app.example.com"],
    )
    ids = {f["id"] for f in res["findings"]}
    assert res["verdict"] == "block"
    assert "CORS-REFLECTED-ORIGIN" in ids
    assert "CORS-MISSING-VARY" in ids
    assert "CORS-EXPOSED-SENSITIVE" in ids
    assert "CORS-LONG-MAX-AGE" in ids

    null_res = mod.check_cors({"Access-Control-Allow-Origin": "null"})
    assert any(f["id"] == "CORS-NULL-ORIGIN" for f in null_res["findings"])


def test_generate_hardened_headers_presets() -> None:
    for preset in ("spa", "api", "static", "docs"):
        gen = mod.generate_hardened_headers(
            preset=preset,
            allowed_origins=["https://app.example.com"],
            connect_sources=["https://api.example.com"],
            script_nonce="NonCe1234",
            allow_credentials=True,
            report_uri="https://example.org/csp-report",
        )
        assert gen["preset"] == preset
        assert gen["score"] >= 95
        assert gen["headers"]["Vary"] == "Origin"
        assert "report-uri https://example.org/csp-report" in gen["headers"]["Content-Security-Policy"]
        assert "https://api.example.com" in gen["headers"]["Content-Security-Policy"]


def test_compare_policies_shows_improvement_and_regressions() -> None:
    before = {"Content-Security-Policy": "default-src *"}
    after = mod.generate_hardened_headers(preset="spa")["headers"]
    cmp_res = mod.compare_policies(before, after)
    assert cmp_res["improved"] is True
    assert cmp_res["score_delta"] > 40
    assert "HSTS-MISSING" in cmp_res["resolved_findings"]
    assert cmp_res["csp_changes"]["modified"]

    reg = mod.compare_policies(after, before)
    assert reg["improved"] is False
    assert reg["score_delta"] < 0
    assert len(reg["regressions"]) > 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_hardened_headers", {"preset": "nope"})["ok"] is False
    assert mod.handle_tool("generate_hardened_headers", {
        "preset": "api", "allowed_origins": ["*"], "allow_credentials": True
    })["ok"] is False
    assert mod.handle_tool("parse_csp", {"policy": 123})["ok"] is False

    out = mod.handle_tool("check_cors", {"headers": {}})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "check_cors"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_hardened_headers", "--args", json.dumps({"preset": "static"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] in ("A+", "A")
    assert mod.main(["--tool", "parse_csp", "--args", "{broken"]) == 2
