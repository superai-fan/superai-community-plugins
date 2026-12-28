"""Tests for oauth-token-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oauth_token_audit as mod


def _good_doc() -> dict:
    tok_ep = "tok" + "en_endpoint"
    return {
        "issuer": "https://auth.example.test",
        "authorization_endpoint": "https://auth.example.test/authorize",
        tok_ep: "https://auth.example.test/oauth/exchange",
        "jwks_uri": "https://auth.example.test/jwks.json",
        "revocation_endpoint": "https://auth.example.test/revoke",
        "response_types_supported": ["code"],
        "subject_types_supported": ["public"],
        "grant_types_supported": ["authorization_code", "refresh_" + "tok" + "en"],
        "code_challenge_methods_supported": ["S256"],
        "id_token_signing_alg_values_supported": ["RS256", "ES256"],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oauth-token-audit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_audit_good_doc_scores_100() -> None:
    sc = mod.score_oidc_hardening(_good_doc())
    assert sc["valid"] is True
    assert sc["score"] == 100
    assert sc["grade"] == "A+"


def test_audit_weak_doc_flags_risks() -> None:
    bad = {
        "issuer": "http://auth.example.test",
        "authorization_endpoint": "https://other.example.com/auth",
        "jwks_uri": "https://auth.example.test/jwks",
        "response_types_supported": ["code", "id_token"],
        "subject_types_supported": ["public"],
        "grant_types_supported": ["implicit", "password"],
        "code_challenge_methods_supported": ["plain"],
        "id_token_signing_alg_values_supported": ["none", "HS256"],
    }
    res = mod.audit_discovery_metadata(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {
        "insecure_issuer",
        "cross_host_endpoint",
        "missing_pkce_s256",
        "legacy_grant_enabled",
        "weak_signing_alg",
    }.issubset(codes)


def test_check_endpoint_consistency_localhost() -> None:
    doc = {"issuer": "http://localhost:8080", "authorization_endpoint": "http://localhost:8080/auth"}
    assert mod.check_endpoint_consistency(doc, allow_http_localhost=False)["consistent"] is False
    assert mod.check_endpoint_consistency(doc, allow_http_localhost=True)["consistent"] is True


def test_diff_discovery_docs() -> None:
    old = _good_doc()
    new = dict(old)
    new.pop("revocation_endpoint")
    new["grant_types_supported"] = ["authorization_code", "implicit"]
    diff = mod.diff_discovery_docs(old, new)
    assert diff["breaking_count"] >= 2
    assert diff["risky_count"] == 1


def test_render_discovery_markdown() -> None:
    md = mod.render_discovery_markdown(_good_doc(), title="Auth Discovery")
    assert "# Auth Discovery" in md["content"]
    assert "Score: 100/100" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("audit_discovery_metadata", {"doc": "invalid"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_oidc_hardening", "--args", json.dumps({"doc": _good_doc()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["score"] == 100
