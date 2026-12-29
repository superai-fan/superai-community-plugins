"""Unit tests for wireguard-mesh-lint."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mesh_topology,
    detect_cidr_overlaps,
    handle_tool_call,
    lint_peer_configs,
    render_mermaid_topology,
)
from src.wireguard_mesh_lint import main


def _clean_mesh() -> list[dict]:
    return [
        {
            "id": "hub-a",
            "role": "hub",
            "address": "198.51.100.1/24",
            "endpoint": "node-a.example.test:51820",
            "listen_port": 51820,
            "mtu": 1420,
            "persistent_keepalive": 25,
            "allowed_ips": ["198.51.100.1/32"],
            "links": ["leaf-1", "leaf-2"],
            "pubkey_fingerprint": "fp-hub-a-0001",
            "preshared_key_set": True,
        },
        {
            "id": "leaf-1",
            "role": "leaf",
            "address": "198.51.100.11/24",
            "mtu": 1420,
            "persistent_keepalive": 25,
            "allowed_ips": ["198.51.100.11/32"],
            "links": ["hub-a"],
            "pubkey_fingerprint": "fp-leaf-1-0002",
            "preshared_key_set": True,
            "behind_nat": True,
        },
        {
            "id": "leaf-2",
            "role": "leaf",
            "address": "198.51.100.12/24",
            "mtu": 1420,
            "persistent_keepalive": 25,
            "allowed_ips": ["198.51.100.12/32"],
            "links": ["hub-a"],
            "pubkey_fingerprint": "fp-leaf-2-0003",
            "preshared_key_set": True,
            "behind_nat": True,
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wireguard-mesh-lint"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_mesh_topology",
        "detect_cidr_overlaps",
        "lint_peer_configs",
        "render_mermaid_topology",
    }


def test_audit_mesh_topology_detects_spof_hub() -> None:
    report = audit_mesh_topology(_clean_mesh())
    assert report["valid"] is True
    assert report["summary"]["component_count"] == 1
    assert report["summary"]["spof_peers"] == ["hub-a"]
    assert report["summary"]["asymmetric_edges"] == []


def test_audit_mesh_topology_partition_asymmetry_and_dup_key() -> None:
    peers = _clean_mesh()
    peers[1]["links"] = []  # breaks symmetry
    peers[2]["pubkey_fingerprint"] = peers[0]["pubkey_fingerprint"]
    peers.append({"id": "orphan", "address": "203.0.113.5/24", "links": []})

    report = audit_mesh_topology(peers, require_symmetric=True)
    assert report["valid"] is False
    assert report["summary"]["component_count"] == 2
    assert "orphan" in report["summary"]["isolated_peers"]
    assert len(report["summary"]["asymmetric_edges"]) == 1
    assert len(report["summary"]["duplicate_key_fingerprints"]) == 1


def test_detect_cidr_overlaps_duplicate_and_containment() -> None:
    peers = [
        {"id": "p1", "address": "198.51.100.10/24", "allowed_ips": ["198.51.100.0/24"]},
        {"id": "p2", "address": "198.51.100.10/24", "allowed_ips": ["198.51.100.128/25"]},
        {"id": "p3", "address": "203.0.113.20/24", "allowed_ips": ["203.0.113.0/24"]},
        {"id": "p4", "address": "203.0.113.21/24", "allowed_ips": ["203.0.113.0/24"]},
    ]
    res = detect_cidr_overlaps(peers)
    assert res["valid"] is False
    assert len(res["duplicate_ips"]) == 1
    types = {o["overlap_type"] for o in res["overlaps"]}
    assert "containment" in types
    assert "exact_duplicate" in types


def test_detect_cidr_overlaps_clean_rfc5737() -> None:
    res = detect_cidr_overlaps(_clean_mesh())
    assert res["valid"] is True
    assert res["overlap_count"] == 0
    assert res["duplicate_ips"] == []


def test_lint_peer_configs_happy_path_and_flags() -> None:
    ok = lint_peer_configs(_clean_mesh())
    assert ok["passed"] is True
    assert ok["counts"]["HIGH"] == 0

    bad_peers = [
        {
            "id": "risky-1",
            "mtu": 900,
            "behind_nat": True,
            "persistent_keepalive": 0,
            "endpoint": "bad-endpoint",
            "allowed_ips": ["0.0.0.0/0"],
            "preshared_key_set": False,
        }
    ]
    bad = lint_peer_configs(bad_peers, require_psk=True, allow_full_tunnel=False)
    assert bad["passed"] is False
    rule_ids = {f["rule_id"] for f in bad["findings"]}
    assert "WML-CFG-001" in rule_ids
    assert "WML-CFG-003" in rule_ids
    assert "WML-CFG-007" in rule_ids
    assert "WML-CFG-009" in rule_ids
    assert "WML-CFG-012" in rule_ids


def test_render_mermaid_topology_with_overlap() -> None:
    peers = _clean_mesh()
    peers[0]["allowed_ips"] = ["203.0.113.1/32"]
    peers[1]["allowed_ips"] = ["198.51.100.0/24"]
    peers[2]["allowed_ips"] = ["198.51.100.0/24"]
    peers[1]["links"].append("leaf-2")
    peers[2]["links"].append("leaf-1")

    out = render_mermaid_topology(peers, direction="TD")
    assert out["direction"] == "TD"
    assert out["overlap_pair_count"] == 1
    assert "flowchart TD" in out["mermaid"]
    assert "overlap" in out["mermaid"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("render_mermaid_topology", {"peers": _clean_mesh()})
    assert "flowchart LR" in res["mermaid"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
