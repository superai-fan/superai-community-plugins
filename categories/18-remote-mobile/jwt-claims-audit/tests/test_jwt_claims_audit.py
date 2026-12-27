"""Unit tests for jwt-claims-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_jwt_policy,
    build_unsigned_test_jwt,
    compare_jwt_tokens,
    decode_jwt_offline,
    handle_tool_call,
)
from src.jwt_claims_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-jwt-claims-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "decode_jwt_offline",
        "audit_jwt_policy",
        "compare_jwt_tokens",
        "build_unsigned_test_jwt",
    }


def test_roundtrip_build_and_decode_offline() -> None:
    built = build_unsigned_test_jwt(
        header={"alg": "ES256", "typ": "JWT", "kid": "k1"},
        claims={
            "iss": "https://auth.example.test",
            "aud": ["api.example.test"],
            "sub": "usr-10",
            "jti": "id-abc",
            "iat": 1700000000,
            "exp": 1700001800,
        },
    )
    decoded = decode_jwt_offline(built["token"])
    assert decoded["signature_verified"] is False
    assert decoded["header"]["alg"] == "ES256"
    assert decoded["claims"]["sub"] == "usr-10"


def test_audit_jwt_policy_clean_pass() -> None:
    built = build_unsigned_test_jwt(
        header={"alg": "ES256", "typ": "JWT", "kid": "k-2026"},
        claims={
            "iss": "https://auth.example.test",
            "aud": "api.example.test",
            "sub": "usr-42",
            "jti": "j-1",
            "iat": 1700000000,
            "nbf": 1700000000,
            "exp": 1700001800,
        },
    )
    res = audit_jwt_policy(
        built["token"],
        expected_iss="https://auth.example.test",
        expected_aud="api.example.test",
        now=1700000600,
    )
    assert res["passed"] is True
    assert res["counts"]["HIGH"] == 0


def test_audit_jwt_policy_alg_none_jku_and_sensitive_claim() -> None:
    built = build_unsigned_test_jwt(
        header={"alg": "none", "jku": "https://evil.example.test/jwks"},
        claims={"sub": "usr-1", "password": "demo-placeholder-value", "iat": 1700000000},
    )
    res = audit_jwt_policy(built["token"], now=1700000100)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "JWT-HDR-002" in ids
    assert "JWT-HDR-005" in ids
    assert "JWT-CLM-001" in ids
    assert "JWT-SEC-001" in ids


def test_audit_jwt_policy_expired_future_nbf_and_aud_mismatch() -> None:
    built = build_unsigned_test_jwt(
        header={"alg": "ES256"},
        claims={
            "iss": "https://wrong.example.test",
            "aud": "other.example.test",
            "iat": 1700000000,
            "nbf": 1700005000,
            "exp": 1700000600,
        },
    )
    res = audit_jwt_policy(
        built["token"],
        expected_iss="https://auth.example.test",
        expected_aud="api.example.test",
        now=1700002000,
    )
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "JWT-CLM-003" in ids
    assert "JWT-CLM-005" in ids
    assert "JWT-CLM-010" in ids
    assert "JWT-CLM-011" in ids


def test_audit_jwt_policy_excessive_ttl_warning() -> None:
    built = build_unsigned_test_jwt(
        header={"alg": "ES256", "kid": "k1"},
        claims={"iat": 1700000000, "exp": 1700500000},
    )
    res = audit_jwt_policy(built["token"], max_ttl_seconds=3600, now=1700000100)
    assert any(f["rule_id"] == "JWT-CLM-008" for f in res["findings"])


def test_compare_jwt_tokens() -> None:
    t1 = build_unsigned_test_jwt({"alg": "ES256", "kid": "k1"}, {"sub": "u1", "scope": "read", "exp": 100})["token"]
    t2 = build_unsigned_test_jwt({"alg": "ES256", "kid": "k2"}, {"sub": "u1", "scope": "read write", "exp": 200, "role": "ops"})["token"]
    diff = compare_jwt_tokens(t1, t2)
    assert diff["identical_claims"] is False
    assert diff["header_diff"]["changed"]["kid"] == {"before": "k1", "after": "k2"}
    assert "role" in diff["claims_diff"]["added"]


def test_decode_invalid_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="3-segment"):
        decode_jwt_offline("only.two")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
