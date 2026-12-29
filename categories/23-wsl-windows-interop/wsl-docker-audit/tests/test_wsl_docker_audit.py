"""Unit tests for wsl-docker-audit."""

from __future__ import annotations

import json
import pytest

from src.wsl_docker_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_compose_spec,
    audit_volume_mounts,
    detect_port_clashes,
    handle_tool_call,
    main,
    suggest_volume_optimizations,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-docker-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_compose_spec",
        "audit_volume_mounts",
        "detect_port_clashes",
        "suggest_volume_optimizations",
    }


def test_audit_compose_spec_clean() -> None:
    services = {
        "api": {
            "image": "python:3.12-slim",
            "user": "1000:1000",
            "restart": "unless-stopped",
            "ports": ["8000:8000"],
            "volumes": ["app_data:/data"],
            "healthcheck": {"test": ["CMD", "true"]},
            "logging": {"options": {"max-size": "10m"}},
        }
    }
    res = audit_compose_spec(services)
    assert res["valid"] is True
    assert res["health_score"] == 100


def test_audit_compose_spec_catches_all_risks() -> None:
    services = {
        "web": {
            "image": "nginx:latest",
            "user": "root",
            "privileged": True,
            "restart": "sometimes",
            "ports": ["80:80"],
            "volumes": ["/mnt/e/proj/node_modules:/app/node_modules"],
        },
        "api": {
            "image": "python:3.12",
            "ports": ["80:8000"],
        },
    }
    res = audit_compose_spec(services)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "SLOW_MNT_HOT_BIND",
        "UNPINNED_IMAGE",
        "ROOT_USER",
        "PRIVILEGED_SERVICE",
        "INVALID_RESTART_POLICY",
        "PRIVILEGED_HOST_PORT",
        "HOST_PORT_CLASH",
        "UNBOUNDED_LOGS",
        "MISSING_HEALTHCHECK",
    } <= codes


def test_audit_volume_mounts_classification() -> None:
    res = audit_volume_mounts({
        "svc": {
            "volumes": [
                "named:/data",
                "/srv/app:/app",
                "/mnt/e/cache:/cache",
                "/var/run/tmp",
            ]
        }
    })
    assert res["counts"]["named_volume"] == 1
    assert res["counts"]["native_bind"] == 1
    assert res["counts"]["cross_os_bind"] == 1
    assert res["counts"]["anonymous"] == 1


def test_detect_port_clashes_invalid() -> None:
    res = detect_port_clashes({"bad": {"ports": ["abc:def"]}})
    assert res["valid"] is False
    assert any(f["code"] == "INVALID_PORT_SPEC" for f in res["findings"])


def test_suggest_volume_optimizations() -> None:
    res = suggest_volume_optimizations({
        "web": {"volumes": ["/mnt/e/proj/node_modules:/app/node_modules"]}
    })
    assert res["suggestion_count"] == 1
    assert res["suggestions"][0]["compose_mount"] == "web_app_node_modules_vol:/app/node_modules"


def test_detect_port_clashes_distinct_protocols() -> None:
    res = detect_port_clashes({
        "tcp_svc": {"ports": ["9000:9000/tcp"]},
        "udp_svc": {"ports": ["9000:9000/udp"]},
    })
    assert res["valid"] is True
    assert res["clash_count"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("detect_port_clashes", {"services": {"a": {"ports": ["8080:8080"]}}})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
