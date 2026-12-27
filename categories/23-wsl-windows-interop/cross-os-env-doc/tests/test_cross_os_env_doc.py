"""Unit tests for cross-os-env-doc."""

from __future__ import annotations

import json
import pytest

from src.cross_os_env_doc import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_setup_spec,
    build_verification_matrix,
    compile_onboarding_guide,
    evaluate_machine_readiness,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cross-os-env-doc"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compile_onboarding_guide",
        "build_verification_matrix",
        "audit_setup_spec",
        "evaluate_machine_readiness",
    }


def test_audit_setup_spec_clean() -> None:
    spec = {
        "project": "demo-app",
        "tools": [{"name": "python", "version": "3.12"}],
        "env_keys": [{"key": "APP_PORT", "description": "Server port", "required": True}],
        "services": [{"name": "api", "port": 8000}],
    }
    res = audit_setup_spec(spec)
    assert res["valid"] is True
    assert res["spec_score"] == 100


def test_audit_setup_spec_catches_errors() -> None:
    spec = {
        "tools": [{"name": "python", "version": ""}, {"name": "python", "version": "3.12"}],
        "env_keys": [{"key": "KEY_A"}, {"key": "KEY_A"}],
        "services": [{"name": "a", "port": 8000}, {"name": "b", "port": 8000}, {"name": "c", "port": 99999}],
    }
    res = audit_setup_spec(spec)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "DUPLICATE_TOOL",
        "MISSING_TOOL_VERSION",
        "DUPLICATE_ENV_KEY",
        "UNDOCUMENTED_ENV_KEY",
        "DUPLICATE_SERVICE_PORT",
        "INVALID_SERVICE_PORT",
    } <= codes


def test_compile_onboarding_guide() -> None:
    spec = {
        "project": "my-service",
        "tools": [{"name": "node", "version": "20.0", "verify_hint": "node --version"}],
        "env_keys": [{"key": "LOG_LEVEL", "description": "Logging level", "required": False}],
        "services": [{"name": "web", "port": 3000}],
    }
    res = compile_onboarding_guide(spec, platforms=["windows", "wsl"])
    assert "my-service" in res["markdown"]
    assert "`node --version`" in res["markdown"]
    assert "`localhost:3000`" in res["markdown"]


def test_build_verification_matrix_formats() -> None:
    spec = {
        "project": "demo",
        "tools": [{"name": "git", "version": "2.40"}],
        "env_keys": [{"key": "APP_MODE", "required": True}],
        "services": [{"name": "api", "port": 8000}],
    }
    md = build_verification_matrix(spec, output_format="markdown")
    assert md["row_count"] == 3
    assert "| Kind | Item | Requirement | Windows | WSL | Linux |" in md["rendered"]

    js = build_verification_matrix(spec, output_format="json")
    assert len(json.loads(js["rendered"])["rows"]) == 3


def test_evaluate_machine_readiness_ready_and_gaps() -> None:
    spec = {
        "tools": [
            {"name": "python", "version": "3.12"},
            {"name": "node", "version": "20.0"},
        ],
        "env_keys": [{"key": "APP_PORT", "required": True}],
    }
    ready = evaluate_machine_readiness(
        spec,
        {"tools": {"python": "3.12.7", "node": "22.1.0"}, "env_keys": ["APP_PORT"]},
    )
    assert ready["ready"] is True
    assert ready["readiness_pct"] == 100.0

    gaps = evaluate_machine_readiness(
        spec,
        {"tools": {"python": "3.11.5"}, "env_keys": []},
    )
    assert gaps["ready"] is False
    assert gaps["missing_tools"] == ["node"]
    assert gaps["version_mismatches"][0]["tool"] == "python"
    assert gaps["missing_env_keys"] == ["APP_PORT"]


def test_build_verification_matrix_invalid_format() -> None:
    with pytest.raises(ValueError):
        build_verification_matrix({}, output_format="csv")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_setup_spec", {"spec": {"project": "ok"}})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
