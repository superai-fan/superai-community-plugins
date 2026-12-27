"""Tests for chat-bot-cmd-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chat_bot_cmd_lint as mod


def _sample_cmds() -> list[dict]:
    return [
        {
            "name": "deploy",
            "aliases": ["ship"],
            "scope": "admin",
            "description": "Deploy a service revision",
            "options": [
                {"name": "env", "type": "string", "required": True},
                {"name": "dry-run", "type": "boolean", "required": False},
            ],
        },
        {
            "name": "status",
            "aliases": ["health"],
            "scope": "member",
            "description": "Show current system health",
            "options": [],
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chat-bot-cmd-lint"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_command_catalog_pass() -> None:
    res = mod.validate_command_catalog(_sample_cmds())
    assert res["verdict"] == "pass"
    assert res["command_count"] == 2


def test_validate_command_catalog_bad_name_and_ordering() -> None:
    bad = [
        {
            "name": "BadName",
            "description": "D" * 120,
            "scope": "root",
            "options": [
                {"name": "opt1", "type": "string", "required": False},
                {"name": "req2", "type": "string", "required": True},
            ],
        }
    ]
    res = mod.validate_command_catalog(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"INVALID_COMMAND_NAME", "DESCRIPTION_TOO_LONG", "UNKNOWN_SCOPE", "REQUIRED_AFTER_OPTIONAL"} <= codes


def test_detect_alias_collisions_and_confusables() -> None:
    cmds = [
        {"name": "start", "aliases": ["run"]},
        {"name": "stat", "aliases": ["run"]},
    ]
    res = mod.detect_alias_collisions(cmds)
    assert res["clean"] is False
    assert res["collisions"][0]["token"] == "run"
    assert len(res["confusable_pairs"]) == 1


def test_check_argument_ordering() -> None:
    cmd = {"name": "ping", "options": [{"name": "a", "type": "unknown", "required": True}]}
    res = mod.check_argument_ordering(cmd)
    assert res["valid"] is False


def test_diff_command_catalogs_breaking() -> None:
    base = _sample_cmds()
    target = [
        {
            "name": "deploy",
            "scope": "owner",
            "description": "Deploy revision",
            "options": [
                {"name": "env", "type": "string", "required": True},
                {"name": "ticket", "type": "string", "required": True},
            ],
        }
    ]
    diff = mod.diff_command_catalogs(base, target)
    assert diff["is_breaking"] is True
    assert diff["removed_commands"] == ["status"]
    assert diff["scope_changes"][0]["to_scope"] == "owner"


def test_render_command_menu_markdown() -> None:
    md = mod.render_command_menu_markdown(_sample_cmds(), title="Ops Bot")
    assert "# Ops Bot" in md["content"]
    assert "`/deploy`" in md["content"]
    assert "<env> [dry-run]" in md["content"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_command_catalog", {"commands": [], "max_commands": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "validate_command_catalog", "--args", json.dumps({"commands": _sample_cmds()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
