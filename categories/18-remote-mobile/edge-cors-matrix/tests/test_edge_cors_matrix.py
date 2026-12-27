"""Unit tests for edge-cors-matrix."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cors_policy,
    build_cors_matrix,
    handle_tool_call,
    main,
    render_cors_report_md,
    simulate_preflight,
)


def _strict_policy() -> dict:
    return {
        "allowed_origins": ["https://app.example.test", "https://*.sub.example.test"],
        "allowed_methods": ["GET", "POST", "OPTIONS"],
        "allowed_headers": ["Content-Type", "Authorization"],
        "expose_headers": ["X-Request-Id"],
        "allow_credentials": True,
        "max_age_s": 600,
    }


def test_audit_cors_policy_pass() -> None:
    res = audit_cors_policy(_strict_policy())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_cors_policy_flags_wildcard_creds_null_and_http() -> None:
    bad = {
        "allowed_origins": ["*", "null", "http://legacy.example.test"],
        "allowed_methods": ["GET", "TRACE"],
        "allowed_headers": ["*"],
        "allow_credentials": True,
        "max_age_s": 999999,
    }
    res = audit_cors_policy(bad)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"CRS-002", "CRS-004", "CRS-005", "CRS-006", "CRS-008", "CRS-009"}.issubset(codes)


def test_simulate_preflight_allow_with_vary_origin() -> None:
    res = simulate_preflight(
        _strict_policy(),
        origin="https://panel.sub.example.test",
        method="POST",
        request_headers=["Content-Type"],
    )
    assert res["allowed"] is True
    assert res["response_headers"]["Access-Control-Allow-Origin"] == "https://panel.sub.example.test"
    assert res["response_headers"]["Access-Control-Allow-Credentials"] == "true"
    assert res["response_headers"]["Vary"] == "Origin"


def test_simulate_preflight_denies_origin_method_and_header() -> None:
    bad_orig = simulate_preflight(_strict_policy(), origin="https://evil.example.test", method="GET")
    assert bad_orig["allowed"] is False
    assert bad_orig["reason"] == "origin_not_allowed"

    bad_meth = simulate_preflight(_strict_policy(), origin="https://app.example.test", method="DELETE")
    assert bad_meth["allowed"] is False
    assert bad_meth["reason"] == "method_not_allowed"

    bad_hdr = simulate_preflight(_strict_policy(), origin="https://app.example.test", method="POST", request_headers=["X-Custom"])
    assert bad_hdr["allowed"] is False
    assert "header_not_allowed" in bad_hdr["reason"]


def test_simulate_preflight_blocks_star_plus_credentials() -> None:
    pol = {"allowed_origins": ["*"], "allowed_methods": ["GET"], "allow_credentials": True}
    res = simulate_preflight(pol, origin="https://app.example.test", method="GET")
    assert res["allowed"] is False
    assert res["reason"] == "wildcard_with_credentials_invalid"


def test_build_cors_matrix_counts() -> None:
    res = build_cors_matrix(
        _strict_policy(),
        origins=["https://app.example.test", "https://other.example.test"],
        methods=["GET", "DELETE"],
    )
    assert res["total_checks"] == 4
    assert res["allowed_count"] == 1
    assert res["denied_count"] == 3


def test_render_cors_report_md_output() -> None:
    out = render_cors_report_md(_strict_policy(), origins=["https://app.example.test"], methods=["GET", "POST"])
    assert out["status"] == "pass"
    assert "# Edge CORS Policy Audit Report" in out["markdown_report"]
    assert "| https://app.example.test | allow | allow |" in out["markdown_report"]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        audit_cors_policy({}, max_allowed_age_s=-1)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    out = handle_tool_call("audit_cors_policy", {"policy": _strict_policy()})
    assert out["status"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
