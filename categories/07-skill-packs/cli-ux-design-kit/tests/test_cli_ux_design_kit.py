"""Tests for cli-ux-design-kit."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-cli-ux-design-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: cli-ux-design-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_cli_commands() -> None:
    good = handle_tool("audit_cli_commands", {
        "commands": [{"path": "project deploy", "short_flags": ["-f", "-n"], "has_help": True}]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_cli_commands", {
        "commands": [{"path": "a b c d", "short_flags": ["-v", "-v"], "has_help": False}]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_cli_io_contracts() -> None:
    good = handle_tool("audit_cli_io_contracts", {
        "supports_json_output": True,
        "separates_stdout_stderr": True,
        "deterministic_exit_codes": True,
        "respects_no_color_and_tty": True,
        "supports_noninteractive_mode": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_cli_io_contracts", {"separates_stdout_stderr": False, "deterministic_exit_codes": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_cli_errors_and_dx() -> None:
    good = handle_tool("audit_cli_errors_and_dx", {
        "actionable_error_hints": True,
        "has_version_flag": True,
        "has_destructive_commands": True,
        "supports_dry_run": True,
        "suppresses_spinner_on_pipe": True,
        "shell_completions": ["bash", "zsh", "fish"],
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_cli_errors_and_dx", {"has_destructive_commands": True, "supports_dry_run": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_build_cli_checklist() -> None:
    ci = handle_tool("build_cli_checklist", {"profile": "ci_automation"})
    inter = handle_tool("build_cli_checklist", {"profile": "interactive"})
    assert ci["ok"] is True and any("--json" in i["item"] for i in ci["result"]["items"])
    assert inter["ok"] is True and any("--dry-run" in i["item"] for i in inter["result"]["items"])


def test_render_cli_ux_review() -> None:
    rep = handle_tool("render_cli_ux_review", {
        "cli_name": "superctl",
        "commands": [{"path": "plugin list", "short_flags": ["-j"], "has_help": True}],
        "io_contract": {"supports_json_output": True, "separates_stdout_stderr": True, "deterministic_exit_codes": True, "respects_no_color_and_tty": True, "supports_noninteractive_mode": True},
        "dx": {"actionable_error_hints": True, "has_version_flag": True, "suppresses_spinner_on_pipe": True, "shell_completions": ["bash", "zsh"]},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_cli_commands", {"commands": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_cli_checklist", "--args", json.dumps({"profile": "ci_automation"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_items"] == 5
    assert main(["--tool", "build_cli_checklist", "--args", "{bad"]) == 2
