"""Unit tests for ssh-bastion-map."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bastion_graph,
    compute_jump_path,
    emit_proxyjump_config,
    handle_tool_call,
    render_bastion_mermaid,
)
from src.ssh_bastion_map import main


def _sample_graph() -> list[dict]:
    return [
        {
            "id": "bastion-a",
            "host": "bastion-a.example.test",
            "role": "bastion",
            "port": 2222,
            "mfa": True,
            "cert_auth": True,
            "public_exposed": True,
            "can_reach": ["jump-eu"],
        },
        {
            "id": "bastion-b",
            "host": "bastion-b.example.test",
            "role": "bastion",
            "port": 2222,
            "mfa": True,
            "cert_auth": True,
            "public_exposed": True,
            "can_reach": ["jump-eu"],
        },
        {
            "id": "jump-eu",
            "host": "jump-eu.example.test",
            "role": "jump",
            "port": 22,
            "mfa": True,
            "public_exposed": False,
            "can_reach": ["app-01", "db-01"],
        },
        {
            "id": "app-01",
            "host": "app-01.example.test",
            "role": "target",
            "port": 22,
            "public_exposed": False,
        },
        {
            "id": "db-01",
            "host": "db-01.example.test",
            "role": "target",
            "port": 22,
            "public_exposed": False,
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ssh-bastion-map"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_bastion_graph",
        "compute_jump_path",
        "emit_proxyjump_config",
        "render_bastion_mermaid",
    }


def test_audit_bastion_graph_clean_and_spof_detection() -> None:
    report = audit_bastion_graph(_sample_graph(), max_hops=3)
    assert report["valid"] is True
    assert report["summary"]["cycle_count"] == 0
    assert report["summary"]["unreachable_nodes"] == []
    assert report["summary"]["spof_nodes"] == ["jump-eu"]


def test_audit_bastion_graph_cycle_unreachable_and_exposed() -> None:
    nodes = [
        {"id": "b1", "role": "bastion", "mfa": False, "can_reach": ["j1"]},
        {"id": "j1", "role": "jump", "mfa": True, "can_reach": ["j2"]},
        {"id": "j2", "role": "jump", "mfa": True, "can_reach": ["j1"]},
        {"id": "isolated", "role": "target", "public_exposed": True},
    ]
    report = audit_bastion_graph(nodes)
    assert report["valid"] is False
    ids = {f["rule_id"] for f in report["findings"]}
    assert "SBM-004" in ids  # cycle
    assert "SBM-005" in ids  # unreachable
    assert "SBM-007" in ids  # exposed non-bastion
    assert "SBM-008" in ids  # missing MFA


def test_compute_jump_path_shortest_and_unreachable() -> None:
    path = compute_jump_path(_sample_graph(), target="app-01")
    assert path["reachable"] is True
    assert path["hop_count"] == 2
    assert path["path"] == ["bastion-a", "jump-eu", "app-01"]
    assert path["proxy_jump"] == "bastion-a,jump-eu"

    nodes = _sample_graph() + [{"id": "orphan", "role": "target"}]
    unreach = compute_jump_path(nodes, target="orphan")
    assert unreach["reachable"] is False


def test_emit_proxyjump_config_has_no_secret_paths() -> None:
    out = emit_proxyjump_config(_sample_graph(), default_user="deploy", identity_ref="hardware-key-slot-1")
    assert out["host_count"] == 5
    cfg = out["config"]
    assert "ProxyJump bastion-a,jump-eu" in cfg
    assert "ForwardAgent no" in cfg
    assert "StrictHostKeyChecking yes" in cfg
    assert "hardware-key-slot-1" in cfg


def test_render_bastion_mermaid() -> None:
    out = render_bastion_mermaid(_sample_graph(), direction="TD")
    assert out["direction"] == "TD"
    assert out["edge_count"] == 4
    assert "flowchart TD" in out["mermaid"]
    assert "n_bastion_a --> n_jump_eu" in out["mermaid"]


def test_invalid_target_raises() -> None:
    with pytest.raises(ValueError, match="not found"):
        compute_jump_path(_sample_graph(), target="missing-host")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("render_bastion_mermaid", {"nodes": _sample_graph()})
    assert "flowchart LR" in res["mermaid"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
