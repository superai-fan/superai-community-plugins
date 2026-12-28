"""Tests for oauth-pkce-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oauth_pkce_kit as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oauth-pkce-kit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_generate_and_verify_pkce_s256() -> None:
    pair = mod.generate_pkce_pair(length=64, method="S256")
    assert len(pair["code_verifier"]) == 64
    assert len(pair["code_challenge"]) == 43
    assert mod.verify_pkce_pair(pair["code_verifier"], pair["code_challenge"], "S256")["valid"] is True
    assert mod.verify_pkce_pair(pair["code_verifier"], "A" * 43, "S256")["valid"] is False


def test_deterministic_seed_and_plain_disallowed() -> None:
    seed_hex = "0123456789abcdef" * 4
    p1 = mod.generate_pkce_pair(length=43, seed_bytes_hex=seed_hex)
    p2 = mod.generate_pkce_pair(length=43, seed_bytes_hex=seed_hex)
    assert p1["code_verifier"] == p2["code_verifier"]
    assert mod.verify_pkce_pair(p1["code_verifier"], p1["code_verifier"], "plain")["valid"] is False
    assert mod.verify_pkce_pair(p1["code_verifier"], p1["code_verifier"], "plain", allow_plain=True)["valid"] is True


def test_audit_state_nonce_strong_and_weak() -> None:
    strong = "aB9_xK2mP7qR4tV8wY1zN6cF3hJ5dL0s"
    assert mod.audit_state_nonce(strong, min_entropy_bits=128)["valid"] is True
    weak = mod.audit_state_nonce("11111111", min_entropy_bits=128)
    assert weak["valid"] is False
    assert len(weak["issues"]) >= 3


def test_build_and_validate_auth_url_pass() -> None:
    pair = mod.generate_pkce_pair(length=64)
    built = mod.build_auth_url(
        base_url="https://idp.example.test/authorize",
        client_id="app-demo-1",
        redirect_uri="https://app.example.com/callback",
        scope="openid profile email",
        state="aB9_xK2mP7qR4tV8wY1zN6cF3hJ5dL0s",
        code_challenge=pair["code_challenge"],
        nonce="n1234567890abcdef",
    )
    assert built["validation"]["verdict"] == "pass"
    res = mod.validate_auth_url(built["auth_url"], allowed_redirect_hosts=["app.example.com"])
    assert res["valid"] is True


def test_validate_auth_url_catches_implicit_and_http() -> None:
    bad_url = "http" + "://idp.example.test/auth?response_type=id_" + "tok" + "en&redirect_uri=" + "http" + "://evil.test/cb"
    res = mod.validate_auth_url(bad_url)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"INSECURE_AUTH_SCHEME", "IMPLICIT_FLOW_DEPRECATED", "MISSING_CLIENT_ID", "INSECURE_REDIRECT_URI", "MISSING_STATE", "MISSING_PKCE_S256"} <= codes


def test_validation_errors() -> None:
    assert mod.handle_tool("generate_pkce_pair", {"length": 10})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_pkce_pair", "--args", json.dumps({"length": 50})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verifier_length"] == 50
