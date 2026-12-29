"""Unit tests for remote-env-verify."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_prod_debug_flags,
    compare_env_parity,
    generate_env_template,
    handle_tool_call,
    validate_env_manifest,
)
from src.remote_env_verify import main


def _schema() -> dict:
    return {
        "APP_URL": {"type": "url", "required": True, "description": "Public base URL"},
        "PORT": {"type": "int", "required": True, "default": 8080},
        "LOG_LEVEL": {"type": "string", "enum": ["INFO", "WARN", "ERROR", "DEBUG"], "default": "INFO"},
        "API_TOKEN": {"type": "string", "required": True, "secret": True, "min_len": 12},
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-remote-env-verify"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_env_manifest",
        "compare_env_parity",
        "generate_env_template",
        "audit_prod_debug_flags",
    }


def test_validate_env_manifest_prod_clean() -> None:
    cfg = {
        "APP_URL": "https://app.example.com",
        "PORT": "8080",
        "LOG_LEVEL": "INFO",
        "API_TOKEN": "runtime-injected-value",
    }
    res = validate_env_manifest("prod", cfg, _schema())
    assert res["passed"] is True
    assert res["counts"]["HIGH"] == 0


def test_validate_env_manifest_catches_errors_and_prod_debug() -> None:
    bad = {
        "APP_URL": "http://app.example.com",
        "PORT": "not-a-number",
        "LOG_LEVEL": "DEBUG",
        "DEBUG": "true",
        "API_TOKEN": "changeme",
    }
    res = validate_env_manifest("prod", bad, _schema())
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "REV-SCH-002" in ids
    assert "REV-SCH-003" in ids
    assert "REV-SCH-006" in ids
    assert "REV-DBG-001" in ids


def test_compare_env_parity_masks_secrets() -> None:
    envs = {
        "dev": {"APP_URL": "https://dev.example.test", "API_TOKEN": "demo-dev"},
        "prod": {"APP_URL": "https://app.example.com", "API_TOKEN": "demo-prod", "PORT": "8080"},
    }
    res = compare_env_parity(envs, mask_secrets=True)
    assert res["in_parity"] is False
    assert res["missing_by_env"]["dev"] == ["PORT"]
    assert res["matrix"]["API_TOKEN"]["prod"] == "***MASKED***"


def test_generate_env_template_safe_runtime_placeholder() -> None:
    tpl = generate_env_template(_schema())
    assert tpl["key_count"] == 4
    assert "API_TOKEN=<SET_AT_RUNTIME>" in tpl["template_text"]
    assert "PORT=8080" in tpl["template_text"]


def test_audit_prod_debug_flags_wildcards() -> None:
    res = audit_prod_debug_flags({"CORS_ORIGINS": "*", "SKIP_TLS_VERIFY": "1", "LOG_LEVEL": "TRACE"})
    assert res["passed"] is False
    assert res["high_count"] == 2
    assert any(f["rule_id"] == "REV-DBG-002" for f in res["findings"])


def test_compare_env_parity_requires_two_envs() -> None:
    with pytest.raises(ValueError, match="at least 2"):
        compare_env_parity({"only": {"A": "1"}})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_prod_debug_flags", {"config": {"LOG_LEVEL": "INFO"}})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
