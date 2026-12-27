"""Tests for api-gateway-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-api-gateway-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: api-gateway-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_auth_and_cors() -> None:
    good = handle_tool("audit_auth_and_cors", {
        "auth_mode": "jwt",
        "validates_audience": True,
        "strips_internal_headers": True,
        "cors_origins": ["https://app.example.com"],
        "cors_allow_credentials": True,
        "logs_redact_auth_headers": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_auth_and_cors", {
        "auth_mode": "jwt",
        "validates_audience": False,
        "strips_internal_headers": False,
        "cors_origins": ["*"],
        "cors_allow_credentials": True,
        "logs_redact_auth_headers": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_audit_rate_limits() -> None:
    good = handle_tool("audit_rate_limits", {
        "routes": [{"path": "/v1/orders", "limit_per_min": 600, "burst": 100, "scoped_by": "tenant", "returns_retry_after": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_rate_limits", {
        "routes": [{"path": "/v1/open", "limit_per_min": 0, "burst": 50, "scoped_by": "", "returns_retry_after": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_routing_resilience() -> None:
    res = handle_tool("audit_routing_resilience", {
        "versioning_mode": "path",
        "propagates_traceparent": True,
        "routes": [
            {"path": "/v1/pay", "method": "POST", "timeout_ms": 5000, "circuit_breaker": True, "retries": 2},
            {"path": "/v1/items", "method": "GET", "timeout_ms": 0, "circuit_breaker": False, "retries": 1},
        ],
    })
    assert res["ok"] is True and res["result"]["status"] == "BLOCKED"
    assert len(res["result"]["blockers"]) == 2


def test_build_checklist_and_render() -> None:
    chk = handle_tool("build_gateway_checklist", {"profile": "public_api", "browser_clients": True})
    assert chk["ok"] is True and chk["result"]["total_items"] == 7

    rep = handle_tool("render_gateway_review", {
        "gateway_name": "edge-gw",
        "auth_cors": {"auth_mode": "mtls", "strips_internal_headers": True, "cors_origins": ["https://ui.example.com"]},
        "rate_limit_routes": [{"path": "/v1/data", "limit_per_min": 300, "burst": 60, "scoped_by": "api_key", "returns_retry_after": True}],
        "resilience": {"versioning_mode": "path", "propagates_traceparent": True, "routes": [{"path": "/v1/data", "method": "GET", "timeout_ms": 3000, "circuit_breaker": True, "retries": 1}]},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_auth_and_cors", {"auth_mode": "basic"})["ok"] is False
    assert handle_tool("audit_rate_limits", {"routes": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_gateway_checklist", "--args", json.dumps({"profile": "bff", "browser_clients": False})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_items"] == 4
    assert main(["--tool", "build_gateway_checklist", "--args", "{bad"]) == 2


def test_non_tls_cors_warns_without_blocking() -> None:
    res = handle_tool("audit_auth_and_cors", {
        "auth_mode": "api_key_plus_hmac",
        "strips_internal_headers": True,
        "cors_origins": ["http://partner.example.com"],
        "cors_allow_credentials": False,
    })
    assert res["ok"] is True and res["result"]["status"] == "CONDITIONAL"
    assert any("Non-TLS" in w for w in res["result"]["warnings"])
