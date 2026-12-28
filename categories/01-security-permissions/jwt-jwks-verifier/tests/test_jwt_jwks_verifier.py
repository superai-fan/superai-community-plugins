"""Tests for jwt-jwks-verifier plugin."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import jwt_jwks_verifier as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_STRONG_KEY = "unit-test-hmac-key-0123456789-abcdefghijklmnopqrstuvwxyz-ABCDEFGH"


def _b64(obj: dict) -> str:
    raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-jwt-jwks-verifier"
    assert manifest["slug"] == "jwt-jwks-verifier"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_sign_and_verify_hs_algorithms() -> None:
    for alg in ("HS256", "HS384", "HS512"):
        signed = mod.sign_jwt_hs(
            {"sub": "alice", "iss": "https://example.com", "aud": "api", "iat": 1000, "nbf": 1000, "exp": 2000},
            secret=_STRONG_KEY,
            alg=alg,
            header={"kid": "k1"},
        )
        assert signed["warnings"] == []
        res = mod.verify_jwt_hs(
            signed["token"],
            secret=_STRONG_KEY,
            now=1500,
            issuer="https://example.com",
            audience="api",
            max_ttl_seconds=3600,
        )
        assert res["valid"] is True
        assert res["signature_valid"] is True
        assert res["alg"] == alg


def test_verify_rejects_wrong_secret_and_disallowed_alg() -> None:
    signed = mod.sign_jwt_hs({"sub": "bob", "exp": 2000}, secret=_STRONG_KEY, alg="HS256")
    bad_sig = mod.verify_jwt_hs(signed["token"], secret="wrong-key-1234567890-1234567890-123456", now=1000)
    assert bad_sig["valid"] is False
    assert bad_sig["signature_valid"] is False

    bad_alg = mod.verify_jwt_hs(signed["token"], secret=_STRONG_KEY, allowed_algs=["HS512"], now=1000)
    assert bad_alg["valid"] is False
    assert any("allowed_algs" in e for e in bad_alg["errors"])


def test_alg_none_downgrade_detected() -> None:
    forged = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64({'sub': 'admin'})}."
    decoded = mod.decode_jwt(forged)
    assert decoded["risk_level"] == "critical"
    ids = {f["id"] for f in decoded["findings"]}
    assert "JWT-ALG-NONE" in ids
    assert "JWT-EMPTY-SIG" in ids

    verified = mod.verify_jwt_hs(forged, secret=_STRONG_KEY)
    assert verified["valid"] is False
    assert any("none" in e.lower() for e in verified["errors"])


def test_validate_claims_time_issuer_audience_and_ttl() -> None:
    res = mod.validate_claims(
        {"iss": "https://other.test", "aud": ["a", "b"], "iat": 1000, "nbf": 1200, "exp": 5000},
        now=1000,
        leeway=10,
        issuer="https://example.com",
        audience="c",
        required_claims=["sub"],
        max_ttl_seconds=1800,
    )
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert {"CLAIM-MISSING", "CLAIM-NOT-YET-VALID", "CLAIM-TTL-TOO-LONG", "CLAIM-ISS-MISMATCH", "CLAIM-AUD-MISMATCH"} <= codes

    expired = mod.validate_claims({"exp": 500}, now=600, leeway=10)
    assert expired["valid"] is False
    assert expired["errors"][0]["code"] == "CLAIM-EXPIRED"


def test_audit_jwks_catches_leaks_and_weak_keys() -> None:
    weak_mod = base64.urlsafe_b64encode(b"\x01" * 128).rstrip(b"=").decode("ascii")
    jwks = {
        "keys": [
            {"kty": "RSA", "kid": "r1", "use": "sig", "alg": "RS256", "n": weak_mod, "e": "AQAB"},
            {"kty": "EC", "kid": "r1", "crv": "P-256", "d": "private-leak"},
            {"kty": "oct", "kid": "s1", "k": "abc"},
        ]
    }
    report = mod.audit_jwks(jwks)
    assert report["verdict"] == "block"
    assert report["rotation_ready"] is False
    ids = {f["id"] for f in report["findings"]}
    assert {"JWKS-WEAK-RSA", "JWKS-DUPLICATE-KID", "JWKS-PRIVATE-MATERIAL", "JWKS-SYMMETRIC-PUBLIC"} <= ids


def test_audit_jwks_clean_rotation_ready() -> None:
    good_mod = base64.urlsafe_b64encode(b"\x01" * 256).rstrip(b"=").decode("ascii")
    jwks = {
        "keys": [
            {"kty": "RSA", "kid": "k-2026-01", "use": "sig", "alg": "RS256", "n": good_mod, "e": "AQAB"},
            {"kty": "EC", "kid": "k-2026-02", "use": "sig", "alg": "ES256", "crv": "P-256", "x": "AA", "y": "BB"},
        ]
    }
    report = mod.audit_jwks(jwks)
    assert report["verdict"] == "pass"
    assert report["rotation_ready"] is True
    assert report["signing_keys"] == 2


def test_decode_embedded_header_refs_and_bearer_prefix() -> None:
    tok = f"Bearer {_b64({'alg': 'RS256', 'jku': 'https://example.org/jwks'})}.{_b64({'sub': 'u1'})}.AAAA"
    dec = mod.decode_jwt(tok)
    ids = {f["id"] for f in dec["findings"]}
    assert "JWT-EMBEDDED-KEY-REF" in ids
    assert "JWT-MISSING-EXP" in ids


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("decode_jwt", {"token": "only.two"})["ok"] is False
    assert mod.handle_tool("decode_jwt", {"token": "a.b.c.d.e"})["ok"] is False
    assert mod.handle_tool("audit_jwks", {"jwks": {}})["ok"] is False
    assert mod.handle_tool("sign_jwt_hs", {"payload": {}, "secret": "x", "alg": "RS256"})["ok"] is False

    out = mod.handle_tool("sign_jwt_hs", {"payload": {"sub": "demo"}, "secret": _STRONG_KEY})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "sign_jwt_hs"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "decode_jwt", "--args", json.dumps({"token": out["result"]["token"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["payload"]["sub"] == "demo"
    assert mod.main(["--tool", "decode_jwt", "--args", "{bad"]) == 2
