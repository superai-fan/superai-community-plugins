"""Unit tests for remote-env-matrix."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_port_exposure,
    build_env_matrix,
    build_remediation_plan,
    detect_fleet_drift,
    handle_tool_call,
)
from src.remote_env_matrix import main


def _fleet() -> list[dict]:
    return [
        {
            "hostname": "node-a.example.test",
            "env_name": "prod",
            "runtime": "python 3.12.4",
            "os": "linux-6.8",
            "packages": {"openssl": "3.0.14", "nginx": "1.26.1"},
            "env": {"LOG_LEVEL": "INFO", "API_TOKEN": "placeholder-a"},
            "ports": [443],
        },
        {
            "hostname": "node-b.example.test",
            "env_name": "prod",
            "runtime": "python 3.12.4",
            "os": "linux-6.8",
            "packages": {"openssl": "3.0.14", "nginx": "1.26.1"},
            "env": {"LOG_LEVEL": "INFO", "API_TOKEN": "placeholder-a"},
            "ports": [443],
        },
        {
            "hostname": "node-c.example.test",
            "env_name": "prod",
            "runtime": "python 3.11.9",
            "os": "linux-6.8",
            "packages": {"openssl": "3.0.12", "nginx": "1.26.1"},
            "env": {"LOG_LEVEL": "DEBUG", "API_TOKEN": "placeholder-b"},
            "ports": [443, 5432],
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-remote-env-matrix"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "detect_fleet_drift",
        "build_env_matrix",
        "build_remediation_plan",
        "audit_port_exposure",
    }


def test_detect_fleet_drift_majority_and_masking() -> None:
    report = detect_fleet_drift(_fleet())
    assert report["in_sync"] is False
    assert report["baseline_source"] == "fleet_majority"
    assert report["drifted_hosts"] == ["node-c.example.test"]
    assert report["conformance_pct"] < 100.0
    env_drifts = [d for d in report["drift_items"] if d["dimension"] == "env" and d["key"] == "API_TOKEN"]
    assert len(env_drifts) == 1
    assert env_drifts[0]["expected"] == "***MASKED***"
    assert env_drifts[0]["actual"] == "***MASKED***"


def test_detect_fleet_drift_explicit_baseline_and_ignore() -> None:
    hosts = _fleet()[:2]
    report = detect_fleet_drift(hosts, baseline_host="node-a.example.test")
    assert report["in_sync"] is True
    assert report["baseline_source"] == "host:node-a.example.test"
    assert report["conformance_pct"] == 100.0

    with_diff = _fleet()
    ignored = detect_fleet_drift(with_diff, ignore_env_keys=["LOG_LEVEL", "API_TOKEN"])
    assert not any(d["dimension"] == "env" for d in ignored["drift_items"])


def test_build_env_matrix_masks_secrets() -> None:
    matrix = build_env_matrix(_fleet(), mask_sensitive=True)
    assert len(matrix["hosts"]) == 3
    assert matrix["env"]["API_TOKEN"]["node-a.example.test"] == "***MASKED***"
    assert matrix["env"]["LOG_LEVEL"]["node-c.example.test"] == "DEBUG"
    assert matrix["ports"]["5432"]["node-c.example.test"] == "open"


def test_build_remediation_plan_waves() -> None:
    plan = build_remediation_plan(_fleet(), baseline_host="node-a.example.test", wave_size=1)
    assert plan["in_sync"] is False
    assert plan["wave_count"] == 1
    assert plan["waves"][0]["hosts"] == ["node-c.example.test"]
    actions = [a["action"] for a in plan["waves"][0]["actions"]]
    assert any("5432" in act for act in actions)
    assert any("openssl" in act for act in actions)


def test_audit_port_exposure_flags_risky_and_disallowed() -> None:
    res = audit_port_exposure(_fleet(), allowed_ports=[443])
    assert res["passed"] is False
    assert res["high_count"] == 1
    assert any(f["port"] == 5432 and "PostgreSQL" in f["reason"] for f in res["findings"])


def test_duplicate_hostname_and_invalid_port_raise() -> None:
    dup = _fleet()[:2]
    dup[1]["hostname"] = dup[0]["hostname"]
    with pytest.raises(ValueError, match="Duplicate hostname"):
        detect_fleet_drift(dup)

    bad = _fleet()[:1]
    bad[0]["ports"] = [70000]
    with pytest.raises(ValueError, match="invalid port"):
        audit_port_exposure(bad)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_env_matrix", {"hosts": _fleet()[:2]})
    assert len(res["hosts"]) == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
