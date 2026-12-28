"""Tests for OAuth JWT Inspector plugin."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import oauth_jwt_inspector as mod


def _make_hs256_token(header: dict, payload: dict, key: str = "unit-test-hmac-key-material-32bytes!") -> str:
    def enc(obj: dict) -> str:
        raw = json.dumps(obj, separators=(",", ":"), sort_keys=True).encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    h_b64 = enc(header)
    p_b64 = enc(payload)
    sig = hmac.new(key.encode("utf-8"), f"{h_b64}.{p_b64}".encode("ascii"), hashlib.sha256).digest()
    s_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii")
    return f"{h_b64}.{p_b64}.{s_b64}"


def test_decode_jwt_and_bearer_prefix() -> None:
    tok = _make_hs256_token(
        {"alg": "HS256", "typ": "JWT", "kid": "k1"},
        {"sub": "user-1", "iss": "https://auth.example.com", "iat": 1700000000, "exp": 1700003600},
    )
    decoded = mod.decode_jwt(f"Bearer {tok}")
    assert decoded["algorithm"] == "HS256"
    assert decoded["key_id"] == "k1"
    assert decoded["payload"]["sub"] == "user-1"
    assert decoded["timestamps_utc"]["iat"].endswith("Z")


def test_audit_jwt_claims_valid_and_expired() -> None:
    tok = _make_hs256_token(
        {"alg": "HS256", "typ": "JWT"},
        {
            "sub": "u1",
            "iss": "https://auth.example.com",
            "aud": ["api-core"],
            "iat": 1700000000,
            "nbf": 1700000000,
            "exp": 1700003600,
        },
    )
    ok = mod.audit_jwt_claims(
        tok,
        now=1700001000,
        expected_issuer="https://auth.example.com",
        expected_audience="api-core",
    )
    assert ok["valid"] is True
    assert ok["lifetime_seconds"] == 3600

    expired = mod.audit_jwt_claims(tok, now=1700005000)
    assert expired["valid"] is False
    assert any(i["claim"] == "exp" for i in expired["issues"])


def test_verify_hs256_valid_wrong_key_and_alg_none() -> None:
    key = "unit-test-hmac-key-material-32bytes!"
    tok = _make_hs256_token(
        {"alg": "HS256", "typ": "JWT"},
        {"sub": "u1", "iss": "https://auth.example.com", "aud": "web", "iat": 1700000000, "exp": 1700003600},
        key=key,
    )
    good = mod.verify_hs256_jwt(tok, key, now=1700001000, expected_issuer="https://auth.example.com", expected_audience="web")
    assert good["signature_valid"] is True
    assert good["verified"] is True

    bad_key = mod.verify_hs256_jwt(tok, "wrong-key-value", now=1700001000)
    assert bad_key["signature_valid"] is False
    assert bad_key["verified"] is False

    none_tok = _make_hs256_token({"alg": "none", "typ": "JWT"}, {"sub": "u1"}, key=key)
    rej = mod.verify_hs256_jwt(none_tok, key)
    assert rej["verified"] is False
    assert "HS256" in rej["reason"]


def test_lint_jwt_security_flags_risks() -> None:
    risky = _make_hs256_token(
        {"alg": "none", "jku": "https://attacker.example.net/keys.json"},
        {"sub": "u1", "password": "plain-value"},
    )
    lint = mod.lint_jwt_security(risky, now=1700000000, secret_length=8)
    rules = {f["rule"] for f in lint["findings"]}
    assert "alg_none" in rules
    assert "remote_header_key" in rules
    assert "sensitive_payload_key" in rules
    assert lint["grade"] == "F"

    clean = _make_hs256_token(
        {"alg": "HS256", "typ": "JWT"},
        {"sub": "u1", "iss": "https://auth.example.com", "aud": "api", "jti": "j1", "iat": 1700000000, "exp": 1700001800},
    )
    good_lint = mod.lint_jwt_security(clean, now=1700000500, secret_length=40)
    assert good_lint["score"] == 100
    assert good_lint["grade"] == "A"


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("decode_jwt", {"token": "only.two"})["ok"] is False
    assert mod.handle_tool("verify_hs256_jwt", {"token": "a.b.c", "secret": ""})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-oauth-jwt-inspector"
    assert len(listed["tools"]) == 4

    tok = _make_hs256_token({"alg": "HS256", "typ": "JWT"}, {"sub": "cli-user", "iat": 1700000000, "exp": 1700003600})
    rc = mod.main(["--tool", "decode_jwt", "--args", json.dumps({"token": tok})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["payload"]["sub"] == "cli-user"


def test_manifest_fields() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID
    assert data["slug"] == "oauth-jwt-inspector"
    assert data["category"] == "身份与通信"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
