"""Unit tests for cross_os_env_lint."""

from __future__ import annotations

import json
import pytest

from src.cross_os_env_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_template_lines,
    check_values_against_schema,
    handle_tool_call,
    main,
    render_config_template,
    validate_env_schema,
)

BS = chr(92)


def test_validate_env_schema_clean() -> None:
    res = validate_env_schema(
        [
            {"key": "APP_PORT", "type": "port", "default": "8080", "required": True},
            {"key": "DEBUG_MODE", "type": "bool", "default": "false"},
            {"key": "SERVICE_TOKEN", "type": "str", "default": "<replace-me>"},
        ]
    )
    assert res["status"] == "pass"
    assert res["score"] == 100


def test_validate_env_schema_flags_errors() -> None:
    res = validate_env_schema(
        [
            {"key": "appPort", "type": "port", "default": "99999"},
            {"key": "APPPORT", "type": "str", "default": "ok"},
            {"key": "API_SECRET", "type": "str", "default": "demo_real_987654"},
            {"key": "DATA_DIR", "type": "path", "default": "e:/data"},
        ]
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "NON_UPPER_SNAKE_KEY" in codes
    assert "INVALID_DEFAULT_FOR_TYPE" in codes
    assert "CASE_COLLISION_KEY" in codes
    assert "SECRET_DEFAULT_NOT_PLACEHOLDER" in codes
    assert "OS_SPECIFIC_PATH_DEFAULT" in codes


def test_audit_template_lines() -> None:
    bs_val = f"DIR=e:{BS}work"
    rep = audit_template_lines(
        [
            "# header",
            "APP_PORT=8080",
            "app_port=9090",
            "API_KEY=literal_demo_value_11",
            "SAFE_TOKEN=<replace-me>",
            bs_val,
            "bad line without equals",
        ]
    )
    codes = {f["code"] for f in rep["findings"]}
    assert rep["status"] == "fail"
    assert "CASE_COLLISION_KEY" in codes
    assert "NON_PLACEHOLDER_SECRET" in codes
    assert "WIN_BACKSLASH_PATH" in codes
    assert "MALFORMED_TEMPLATE_LINE" in codes


def test_check_values_against_schema() -> None:
    fields = [
        {"key": "PORT", "type": "port", "required": True},
        {"key": "MODE", "type": "enum", "enum_values": ["dev", "prod"]},
        {"key": "API_URL", "type": "url"},
    ]
    bad = check_values_against_schema(
        fields,
        {"MODE": "staging", "API_URL": "ftp://invalid", "EXTRA": "1"},
    )
    codes = {f["code"] for f in bad["findings"]}
    assert bad["status"] == "fail"
    assert "MISSING_REQUIRED_KEY" in codes
    assert "TYPE_MISMATCH" in codes
    assert "UNKNOWN_CONFIG_KEY" in codes

    ok = check_values_against_schema(
        fields,
        {"PORT": "3000", "MODE": "dev", "API_URL": "http://localhost:3000"},
    )
    assert ok["status"] == "pass"


def test_render_config_template() -> None:
    out = render_config_template(
        [
            {"key": "Z_TOKEN", "type": "str", "required": True, "desc": "Auth token"},
            {"key": "A_PORT", "type": "port", "default": "8080", "desc": "Listen port"},
        ]
    )
    txt = out["template_text"]
    assert txt.index("A_PORT=8080") < txt.index("Z_TOKEN=<replace-me>")


def test_render_config_template_rejects_invalid_schema() -> None:
    with pytest.raises(ValueError, match="invalid schema"):
        render_config_template([{"key": "9BAD", "type": "str"}])


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("validate_env_schema", {"fields": [{"key": "OK", "type": "bool", "default": "true"}]})
    assert out["status"] == "pass"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-env-lint"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
