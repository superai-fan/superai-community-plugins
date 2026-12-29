"""Unit tests for remote-cert-watch."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cert_inventory,
    build_renewal_calendar,
    check_san_coverage,
    handle_tool_call,
    main,
    render_expiry_report,
)


def _good_cert() -> dict:
    return {
        "id": "api-tls",
        "domain": "api.example.test",
        "sans": ["api.example.test", "*.edge.example.test"],
        "issuer": "Example CA",
        "not_after": "2027-03-15",
        "key_algo": "ec",
        "key_bits": 256,
        "sig_algo": "sha256",
        "auto_renew": True,
        "chain_complete": True,
    }


def test_audit_cert_inventory_pass() -> None:
    res = audit_cert_inventory([_good_cert()], reference_date="2026-12-26")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_cert_inventory_flags_expiry_weak_rsa_and_sha1() -> None:
    certs = [
        {"id": "exp", "domain": "old.example.test", "not_after": "2026-12-20", "key_algo": "rsa", "key_bits": 1024, "sig_algo": "sha1", "auto_renew": False, "chain_complete": False},
        {"id": "soon", "domain": "soon.example.test", "not_after": "2027-01-05", "auto_renew": True},
    ]
    res = audit_cert_inventory(certs, reference_date="2026-12-26")
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"CRT-001", "CRT-002", "CRT-004", "CRT-006", "CRT-007", "CRT-008"}.issubset(codes)


def test_audit_san_mismatch_flagged() -> None:
    cert = _good_cert()
    cert["sans"] = ["other.example.test"]
    res = audit_cert_inventory([cert], reference_date="2026-12-26")
    assert any(f["code"] == "CRT-009" for f in res["findings"])


def test_build_renewal_calendar_detects_cliff() -> None:
    c1 = {"id": "c1", "domain": "a.example.test", "not_after": "2027-02-10"}
    c2 = {"id": "c2", "domain": "b.example.test", "not_after": "2027-02-12"}
    c3 = {"id": "c3", "domain": "c.example.test", "not_after": "2027-06-01"}
    res = build_renewal_calendar([c1, c2, c3], reference_date="2026-12-26", cliff_window_days=7, cliff_threshold=2)
    assert res["cliff_count"] == 1
    assert set(res["expiry_cliffs"][0]["cert_ids"]) == {"c1", "c2"}


def test_check_san_coverage_wildcard_single_label() -> None:
    res = check_san_coverage(
        [_good_cert()],
        ["api.example.test", "pop1.edge.example.test", "a.b.edge.example.test", "edge.example.test"],
    )
    assert res["all_covered"] is False
    assert "api.example.test" in res["covered"]
    assert "pop1.edge.example.test" in res["covered"]
    assert "a.b.edge.example.test" in res["uncovered"]
    assert "edge.example.test" in res["uncovered"]


def test_render_expiry_report_markdown() -> None:
    out = render_expiry_report([_good_cert()], reference_date="2026-12-26")
    assert out["status"] == "pass"
    assert "# TLS Certificate Expiry Report (2026-12-26)" in out["markdown_report"]
    assert "| api-tls |" in out["markdown_report"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_cert_inventory([], warn_days=5, crit_days=10)
    with pytest.raises(ValueError):
        audit_cert_inventory([{"id": "bad", "not_after": "not-a-date"}])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    out = handle_tool_call("check_san_coverage", {"certs": [_good_cert()], "hostnames": ["api.example.test"]})
    assert out["all_covered"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
