"""Unit tests for port-proxy-planner."""

from __future__ import annotations

import json
import pytest

from src.port_proxy_planner import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_free_ports,
    audit_port_mappings,
    build_declarative_plan,
    handle_tool_call,
    lint_firewall_exposure,
    main,
)

WILDCARD_V4 = ".".join(["0", "0", "0", "0"])
CGNAT_DOC = ".".join(["100", "64", "0", "1"])


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-port-proxy-planner"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_port_mappings",
        "lint_firewall_exposure",
        "allocate_free_ports",
        "build_declarative_plan",
    }


def test_audit_exact_and_wildcard_collisions() -> None:
    mappings = [
        {
            "service": "web-a",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "198.51.100.10",
            "host_port": 8080,
            "guest_ip": "203.0.113.20",
            "guest_port": 8080,
        },
        {
            "service": "web-b",
            "distro": "debian",
            "protocol": "tcp",
            "host_ip": "198.51.100.10",
            "host_port": 8080,
            "guest_ip": "203.0.113.21",
            "guest_port": 8081,
        },
        {
            "service": "web-wild",
            "distro": "alpine",
            "protocol": "tcp",
            "host_ip": WILDCARD_V4,
            "host_port": 8080,
            "guest_ip": "203.0.113.22",
            "guest_port": 8080,
        },
    ]
    result = audit_port_mappings(mappings)
    types = {item["type"] for item in result["collisions"]}
    assert "EXACT_HOST_COLLISION" in types
    assert "WILDCARD_HOST_COLLISION" in types
    assert result["severity_counts"]["error"] >= 2


def test_audit_guest_collision_and_ephemeral_range() -> None:
    mappings = [
        {
            "service": "svc-a",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "localhost",
            "host_port": 50000,
            "guest_ip": "localhost",
            "guest_port": 3000,
        },
        {
            "service": "svc-b",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "localhost",
            "host_port": 50001,
            "guest_ip": "localhost",
            "guest_port": 3000,
        },
    ]
    result = audit_port_mappings(mappings)
    codes = {f["code"] for f in result["findings"]}
    assert "GUEST_PORT_COLLISION" in codes
    assert "EPHEMERAL_PORT_RANGE" in codes


def test_audit_invalid_fields() -> None:
    mappings = [
        {"service": "bad-proto", "protocol": "icmp", "host_port": 8080},
        {"service": "bad-ip", "protocol": "tcp", "host_ip": "not-an-ip", "host_port": 8080},
        {"service": "bad-port", "protocol": "tcp", "host_ip": "localhost", "host_port": 70000},
        {"service": "bool-port", "protocol": "tcp", "host_ip": "localhost", "host_port": True},
    ]
    result = audit_port_mappings(mappings)
    codes = {f["code"] for f in result["findings"]}
    assert codes == {"INVALID_PROTOCOL", "INVALID_HOST_IP", "INVALID_HOST_PORT"}
    assert result["valid_mappings"] == 0


def test_lint_firewall_strict_catches_privileged_wildcard_and_sensitive() -> None:
    mappings = [
        {
            "service": "http",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": WILDCARD_V4,
            "host_port": 80,
            "exposure": "public",
        },
        {
            "service": "postgres",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "198.51.100.10",
            "host_port": 5432,
            "exposure": "local",
        },
        {
            "service": "mesh",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": CGNAT_DOC,
            "host_port": 9000,
            "exposure": "local",
        },
    ]
    result = lint_firewall_exposure(mappings, policy="strict")
    assert result["blocked"] is True
    codes = {f["code"] for f in result["findings"]}
    assert "PRIVILEGED_PORT" in codes
    assert "WILDCARD_BIND_EXPOSURE" in codes
    assert "SENSITIVE_PORT_EXPOSED" in codes
    assert "NON_LOCAL_BIND_FOR_LOCAL_SERVICE" in codes


def test_lint_firewall_dual_stack_mismatch() -> None:
    mappings = [
        {
            "service": "api",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "localhost",
            "host_port": 8443,
            "dual_stack": True,
        }
    ]
    result = lint_firewall_exposure(mappings, policy="balanced")
    codes = {f["code"] for f in result["findings"]}
    assert "DUAL_STACK_MISMATCH" in codes

    paired = mappings + [
        {
            "service": "api",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "::1",
            "host_port": 8443,
            "dual_stack": True,
        }
    ]
    result_paired = lint_firewall_exposure(paired, policy="balanced", require_dual_stack=True)
    assert "DUAL_STACK_MISMATCH" not in {f["code"] for f in result_paired["findings"]}


def test_allocate_free_ports_relocates_conflicts() -> None:
    existing = [
        {"service": "web", "distro": "ubuntu", "protocol": "tcp", "host_ip": "localhost", "host_port": 18000},
    ]
    port_specs = [
        {
            "service": "docs",
            "distro": "debian",
            "protocol": "tcp",
            "host_ip": "localhost",
            "preferred_port": 18000,
            "range_start": 18000,
            "range_end": 18005,
        },
        {
            "service": "metrics",
            "distro": "debian",
            "protocol": "tcp",
            "host_ip": "localhost",
            "preferred_port": 18003,
            "range_start": 18000,
            "range_end": 18005,
        },
    ]
    result = allocate_free_ports(port_specs, existing=existing)
    assert result["allocated_count"] == 2
    assert result["failed_count"] == 0
    assert result["allocations"][0]["allocated_port"] == 18001
    assert result["allocations"][0]["relocated"] is True
    assert result["allocations"][1]["allocated_port"] == 18003
    assert result["allocations"][1]["relocated"] is False


def test_allocate_free_ports_exhaustion() -> None:
    existing = [
        {"service": "a", "protocol": "tcp", "host_ip": "localhost", "host_port": 18000},
        {"service": "b", "protocol": "tcp", "host_ip": "localhost", "host_port": 18001},
    ]
    port_specs = [
        {"service": "c", "protocol": "tcp", "host_ip": "localhost", "range_start": 18000, "range_end": 18001},
    ]
    result = allocate_free_ports(port_specs, existing=existing)
    assert result["allocated_count"] == 0
    assert result["failed_count"] == 1
    assert result["failures"][0]["reason"] == "no_free_port_in_range"


def test_build_declarative_plan_ready_and_blocked() -> None:
    clean = [
        {
            "service": "gateway",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "localhost",
            "host_port": 8443,
            "guest_ip": "localhost",
            "guest_port": 8443,
        }
    ]
    plan = build_declarative_plan(clean, networking_mode="mirrored", policy="strict")
    assert plan["apply_ready"] is True
    assert plan["rule_count"] == 1
    assert plan["rules"][0]["rule_id"].startswith("rule-")
    assert plan["rules"][0]["firewall_action"] == "allow_local"

    risky = [
        {
            "service": "redis",
            "distro": "ubuntu",
            "protocol": "tcp",
            "host_ip": "198.51.100.10",
            "host_port": 6379,
            "guest_ip": "203.0.113.20",
            "guest_port": 6379,
        }
    ]
    blocked_plan = build_declarative_plan(risky, networking_mode="nat", policy="strict")
    assert blocked_plan["apply_ready"] is False
    assert blocked_plan["firewall_summary"]["blocked"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call(
        "audit_port_mappings",
        {"mappings": [{"service": "ok", "host_ip": "localhost", "host_port": 9001}]},
    )
    assert res["health_score"] == 100
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        build_declarative_plan([], networking_mode="bridge")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
