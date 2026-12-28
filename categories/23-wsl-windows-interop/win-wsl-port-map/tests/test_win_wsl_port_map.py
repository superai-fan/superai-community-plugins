"""Unit tests for win_wsl_port_map."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_port_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_project_ports,
    audit_port_allocations,
    export_service_config,
    handle_tool_call,
    main,
    plan_distro_port_blocks,
)


def test_allocate_project_ports_deterministic_and_non_overlapping() -> None:
    res = allocate_project_ports(
        projects=[
            {"name": "alpha", "distro": "ubuntu-dev", "services": ["web", {"name": "api", "scheme": "https"}]},
            {"name": "beta", "distro": "alpine-qa", "services": ["worker", "metrics"]},
        ],
        base_port=31000,
        block_size=10,
    )
    assert res["project_count"] == 2
    assert res["service_count"] == 4
    p0, p1 = res["projects"]
    assert p0["start_port"] == 31000 and p0["end_port"] == 31009
    assert p1["start_port"] == 31010 and p1["end_port"] == 31019
    assert p0["services"]["api"]["url"] == "https://localhost:31001"
    ports = [a["port"] for a in res["allocations"]]
    assert len(set(ports)) == len(ports)


def test_allocate_project_ports_skips_reserved_block() -> None:
    res = allocate_project_ports(
        projects=[{"name": "svc", "services": ["http"]}],
        base_port=35000,
        block_size=10,
        reserved_ports=[35005],
    )
    assert res["projects"][0]["start_port"] == 35010


def test_audit_port_allocations_detects_collisions_and_overlap() -> None:
    res = audit_port_allocations(
        allocations=[
            {"project": "alpha", "service": "web", "port": 31000, "host": "localhost"},
            {"project": "beta", "service": "api", "port": 31000, "host": "example.test"},
            {"project": "sys", "service": "http", "port": 80, "host": "localhost"},
        ],
        ranges=[
            {"project": "alpha", "start_port": 31000, "end_port": 31020},
            {"project": "beta", "start_port": 31015, "end_port": 31030},
        ],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "DUPLICATE_PORT_COLLISION" in codes
    assert "NON_LOCALHOST_HOST" in codes
    assert "PRIVILEGED_PORT" in codes
    assert "OVERLAPPING_PORT_RANGE" in codes


def test_audit_port_allocations_clean() -> None:
    res = audit_port_allocations(
        allocations=[
            {"project": "alpha", "service": "web", "port": 31000, "host": "localhost"},
            {"project": "alpha", "service": "api", "port": 31001, "host": "localhost"},
        ],
        ranges=[
            {"project": "alpha", "start_port": 31000, "end_port": 31009},
            {"project": "beta", "start_port": 31010, "end_port": 31019},
        ],
    )
    assert res["status"] == "pass"
    assert res["score"] == 100


def test_export_service_config_localhost_only() -> None:
    out = export_service_config(
        project="demo-app",
        services=[
            {"name": "web", "port": 31000, "scheme": "http"},
            {"name": "api", "port": 31001, "scheme": "http", "path": "v1"},
        ],
    )
    assert out["prefix"] == "DEMO_APP"
    assert out["config_map"]["DEMO_APP_API_URL"] == "http://localhost:31001/v1"
    assert "DEMO_APP_WEB_HOST=localhost" in out["config_text"]
    assert "DEMO_APP_WEB_PORT=31000" in out["config_text"]


def test_plan_distro_port_blocks_with_gap_and_overflow() -> None:
    plan = plan_distro_port_blocks(distros=["ubuntu-dev", "alpine-qa"], base_port=40000, block_size=500, gap=100)
    assert plan["distro_count"] == 2
    assert plan["blocks"][0]["start_port"] == 40000
    assert plan["blocks"][0]["end_port"] == 40499
    assert plan["blocks"][1]["start_port"] == 40600
    assert plan["blocks"][1]["end_port"] == 41099
    with pytest.raises(ValueError, match="overflow"):
        plan_distro_port_blocks(distros=["a", "b"], base_port=65000, block_size=500)


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="duplicate distro"):
        plan_distro_port_blocks(distros=["ubuntu", "UBUNTU"])
    with pytest.raises(ValueError, match="unsupported scheme"):
        export_service_config("app", [{"name": "x", "port": 3000, "scheme": "ftp"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-port-map"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("plan_distro_port_blocks", {"distros": ["dev"], "base_port": 33000, "block_size": 100})
    assert out["blocks"][0]["start_port"] == 33000
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
