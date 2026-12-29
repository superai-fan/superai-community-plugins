"""Unit tests for remote-ssh-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tunnel_policy,
    check_port_conflicts,
    generate_hardening_plan,
    handle_tool_call,
    lint_bastion_routes,
    main,
)


def _compliant_tunnel() -> dict:
    return {
        "id": "t-api",
        "bind_host": "localhost",
        "bind_port": 8443,
        "target_host": "api.example.test",
        "target_port": 443,
        "protocol": "tcp",
        "owner": "platform-sre",
        "expires_at": "2027-02-01",
        "mfa_required": True,
        "allowed_sources": ["198.51.100.0/24"],
    }


def test_audit_tunnel_policy_pass() -> None:
    res = audit_tunnel_policy([_compliant_tunnel()], reference_date="2026-12-26")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_tunnel_policy_flags_wildcard_admin_expired_and_broad() -> None:
    bad = {
        "id": "t-bad",
        "bind_host": "0.0.0.0",
        "bind_port": 5432,
        "target_host": "db.example.test",
        "target_port": 5432,
        "owner": "",
        "expires_at": "2026-12-01",
        "mfa_required": False,
        "allowed_sources": ["0.0.0.0/0"],
    }
    res = audit_tunnel_policy([bad], reference_date="2026-12-26")
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"TUN-002", "TUN-004", "TUN-005", "TUN-006", "TUN-008", "TUN-011"}.issubset(codes)


def test_audit_tunnel_policy_missing_and_long_ttl() -> None:
    t1 = _compliant_tunnel()
    t1["id"] = "t-no-exp"
    del t1["expires_at"]
    t2 = _compliant_tunnel()
    t2["id"] = "t-long"
    t2["expires_at"] = "2027-12-31"
    res = audit_tunnel_policy([t1, t2], reference_date="2026-12-26", max_ttl_days=60)
    codes = {f["code"] for f in res["findings"]}
    assert "TUN-007" in codes
    assert "TUN-009" in codes


def test_lint_bastion_routes_clean_and_redundant() -> None:
    nodes = [
        {"id": "edge", "tier": "public"},
        {"id": "b1", "tier": "bastion"},
        {"id": "b2", "tier": "bastion"},
        {"id": "db", "tier": "internal"},
    ]
    routes = [
        {"from": "edge", "to": "b1"},
        {"from": "edge", "to": "b2"},
        {"from": "b1", "to": "db"},
        {"from": "b2", "to": "db"},
    ]
    res = lint_bastion_routes(nodes, routes)
    assert res["has_cycle"] is False
    assert res["bastion_count"] == 2
    assert res["unreachable_internal_nodes"] == []
    assert res["findings"] == []


def test_lint_bastion_routes_bypass_cycle_and_spof() -> None:
    nodes = [
        {"id": "pub", "tier": "public"},
        {"id": "b1", "tier": "bastion"},
        {"id": "app", "tier": "internal"},
        {"id": "iso", "tier": "internal"},
    ]
    routes = [
        {"from": "pub", "to": "app"},
        {"from": "pub", "to": "b1"},
        {"from": "b1", "to": "app"},
        {"from": "app", "to": "b1"},
    ]
    res = lint_bastion_routes(nodes, routes)
    assert res["has_cycle"] is True
    assert "iso" in res["unreachable_internal_nodes"]
    codes = {f["code"] for f in res["findings"]}
    assert {"BST-002", "BST-003", "BST-004", "BST-005"}.issubset(codes)


def test_check_port_conflicts_exact_and_wildcard() -> None:
    tunnels = [
        {"id": "a", "bind_host": "localhost", "bind_port": 8080, "protocol": "tcp"},
        {"id": "b", "bind_host": "localhost", "bind_port": 8080, "protocol": "tcp"},
        {"id": "c", "bind_host": "0.0.0.0", "bind_port": 8080, "protocol": "tcp"},
    ]
    res = check_port_conflicts(tunnels)
    assert res["conflict_count"] == 3
    kinds = {c["kind"] for c in res["conflicts"]}
    assert kinds == {"exact_collision", "wildcard_shadow"}


def test_generate_hardening_plan_combines_sources() -> None:
    t1 = _compliant_tunnel()
    t1["bind_host"] = "0.0.0.0"
    t2 = _compliant_tunnel()
    t2["id"] = "t-dup"
    res = generate_hardening_plan([t1, t2], reference_date="2026-12-26")
    assert res["action_count"] >= 2
    assert "# Remote Tunnel & Bastion Hardening Plan" in res["markdown_plan"]
    assert res["actions"][0]["severity"] == "critical"


def test_error_handling_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        audit_tunnel_policy([{"id": "x", "bind_host": "localhost", "bind_port": 99999}])
    with pytest.raises(ValueError):
        handle_tool_call("invalid", {})

    dispatched = handle_tool_call("check_port_conflicts", {"tunnels": [_compliant_tunnel()]})
    assert dispatched["conflict_count"] == 0

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
