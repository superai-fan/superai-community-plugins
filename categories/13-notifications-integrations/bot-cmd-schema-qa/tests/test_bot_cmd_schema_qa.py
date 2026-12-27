"""Unit tests for bot-cmd-schema-qa."""

from __future__ import annotations

import json

import pytest

from src.bot_cmd_schema_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_command_schemas,
    detect_alias_collisions,
    export_command_docs,
    handle_tool_call,
    main,
    parse_slash_invocation,
)


def _sample_commands() -> list[dict[str, object]]:
    return [
        {
            "name": "deploy",
            "aliases": ["dep"],
            "permission": "operator",
            "description_en": "Trigger a service deployment",
            "description_zh": "触发服务发布部署",
            "options": [
                {"name": "env", "type": "string", "required": True, "choices": ["staging", "prod"]},
                {"name": "dry_run", "type": "boolean", "required": False},
            ],
        },
        {
            "name": "status",
            "aliases": ["st"],
            "permission": "member",
            "description_en": "Show service health summary",
            "description_zh": "查看服务健康摘要",
            "options": [],
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-bot-cmd-schema-qa"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_command_schemas",
        "detect_alias_collisions",
        "parse_slash_invocation",
        "export_command_docs",
    ]


def test_audit_command_schemas_valid() -> None:
    res = audit_command_schemas(_sample_commands())
    assert res["valid"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_audit_catches_ordering_permission_and_collisions() -> None:
    bad = [
        {
            "name": "BadName",
            "permission": "superadmin",
            "description_en": "Broken command",
            "options": [
                {"name": "opt_a", "type": "string", "required": False},
                {"name": "req_b", "type": "weird", "required": True},
            ],
        },
        {"name": "dup", "aliases": ["dp"], "description_en": "One"},
        {"name": "dp", "description_en": "Two"},
    ]
    res = audit_command_schemas(bad)
    assert res["valid"] is False
    assert any("collision" in e for e in res["errors"])
    assert any("before optional" in e for e in res["errors"])
    assert any("permission" in e for e in res["errors"])
    assert any("unsupported arg type" in e for e in res["errors"])


def test_detect_alias_collisions_prefix_warning() -> None:
    res = detect_alias_collisions([{"name": "log"}, {"name": "logs"}])
    assert res["collision_count"] == 0
    assert len(res["prefix_warnings"]) == 1


def test_parse_slash_invocation_valid_and_invalid() -> None:
    ok = parse_slash_invocation("/dep env:prod dry_run:true", _sample_commands())
    assert ok["valid"] is True
    assert ok["command"] == "deploy"
    assert ok["args"] == {"env": "prod", "dry_run": True}

    bad_choice = parse_slash_invocation("/deploy env:dev", _sample_commands())
    assert bad_choice["valid"] is False
    assert any("allowed choices" in e for e in bad_choice["errors"])

    missing_req = parse_slash_invocation("/deploy dry_run:false", _sample_commands())
    assert missing_req["valid"] is False
    assert any("Missing required" in e for e in missing_req["errors"])


def test_export_command_docs_bilingual() -> None:
    doc = export_command_docs(_sample_commands(), title="Ops Bot Reference")
    assert doc["command_count"] == 2
    md = doc["markdown"]
    assert "# Ops Bot Reference" in md
    assert "`/deploy` (aliases: /dep)" in md
    assert "触发服务发布部署" in md
    assert "| `env` | `string` | True | staging, prod |" in md


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="max_description_len"):
        audit_command_schemas([], max_description_len=5)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("audit_command_schemas", {"commands": _sample_commands()})
    assert out["ok"] is True
    assert out["result"]["valid"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
