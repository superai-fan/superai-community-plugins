"""Unit tests for remote-env-schema."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_env_configs,
    generate_schema_docs_md,
    handle_tool_call,
    main,
    parse_kv_lines,
    validate_env_config,
)


def _sample_schema() -> dict:
    return {
        "PORT": {"type": "int", "min": 1, "max": 65535, "required": True, "description": "HTTP port"},
        "DEBUG": {"type": "bool", "default": False},
        "MODE": {"type": "enum", "values": ["dev", "prod"], "required": True},
        "API_URL": {"type": "url", "require_https": True, "required": True},
        "SIGNING_REF": {"type": "secret_ref", "required": True, "secret": True},
    }


def test_validate_env_config_valid_and_redacted() -> None:
    cfg = {
        "PORT": "8080",
        "DEBUG": "true",
        "MODE": "prod",
        "API_URL": "https://api.example.test",
        "SIGNING_REF": "vault://app/signing",
    }
    res = validate_env_config(_sample_schema(), cfg)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["valid"] is True
    assert res["preview"]["PORT"] == 8080
    assert res["preview"]["DEBUG"] is True
    assert res["preview"]["SIGNING_REF"] == "<redacted-ref>"


def test_validate_env_config_errors_without_leaking_secret() -> None:
    bad_secret = "PlainFakeSecret987"
    cfg = {
        "PORT": "99999",
        "MODE": "staging",
        "API_URL": "http://api.example.test",
        "SIGNING_REF": bad_secret,
        "EXTRA": "1",
    }
    res = validate_env_config(_sample_schema(), cfg)
    assert res["valid"] is False
    assert bad_secret not in json.dumps(res)
    codes = {e["code"] for e in res["errors"]}
    assert {"ENV-004", "ENV-005", "ENV-006", "ENV-008", "ENV-010"}.issubset(codes)


def test_validate_allow_unknown_emits_warning() -> None:
    schema = {"HOST": {"type": "str", "required": True}}
    res = validate_env_config(schema, {"HOST": "app.example.test", "NOTE": "ok"}, allow_unknown=True)
    assert res["valid"] is True
    assert res["warning_count"] == 1


def test_parse_kv_lines_comments_duplicates_and_errors() -> None:
    raw = """
    # comment
    export PORT="8080"
    MODE='prod'
    MODE=dev
    BAD_LINE
    """
    res = parse_kv_lines(raw)
    assert res["key_count"] == 2
    assert res["config"]["PORT"] == "8080"
    assert res["duplicate_keys"] == ["MODE"]
    assert res["error_count"] == 1


def test_diff_env_configs_redacts_secrets() -> None:
    src = {"PORT": "8080", "API_TOKEN": "OldFakeTok", "ONLY_OLD": "1"}
    tgt = {"PORT": "9090", "API_TOKEN": "NewFakeTok", "ONLY_NEW": "2"}
    diff = diff_env_configs(src, tgt)
    assert diff["added"] == ["ONLY_NEW"]
    assert diff["removed"] == ["ONLY_OLD"]
    by_key = {c["key"]: c for c in diff["changed"]}
    assert by_key["PORT"]["target"] == "9090"
    assert by_key["API_TOKEN"]["source"] == "<redacted>"
    assert "NewFakeTok" not in json.dumps(diff)


def test_generate_schema_docs_md_table() -> None:
    out = generate_schema_docs_md(_sample_schema(), title="Service Config")
    assert out["key_count"] == 5
    assert "# Service Config" in out["markdown"]
    assert "`PORT`" in out["markdown"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        validate_env_config({"X": {"type": "unknown"}}, {})
    with pytest.raises(ValueError):
        parse_kv_lines(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("parse_kv_lines", {"text": "A=1\nB=2"})
    assert out["key_count"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
