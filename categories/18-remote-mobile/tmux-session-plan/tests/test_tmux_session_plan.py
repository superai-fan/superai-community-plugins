"""Unit tests for tmux-session-plan."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compile_session_layout,
    handle_tool_call,
    lint_startup_commands,
    render_ascii_preview,
    validate_workspace_profile,
)
from src.tmux_session_plan import main


def _sample_profile() -> dict:
    return {
        "name": "ops-edge",
        "target": "tmux",
        "cwd": "/srv/workspace/ops",
        "cols": 120,
        "rows": 36,
        "env": {"APP_MODE": "staging"},
        "windows": [
            {
                "name": "monitor",
                "layout": "main_left",
                "panes": [
                    {"id": "logs", "title": "Logs", "ratio": 60, "cmd": "tail -f /var/log/app.log", "focus": True},
                    {"id": "cpu", "title": "CPU", "ratio": 20, "cmd": "htop"},
                    {"id": "net", "title": "Net", "ratio": 20, "cmd": "ss -tuln"},
                ],
            },
            {
                "name": "shell",
                "layout": "horizontal",
                "panes": [
                    {"id": "left", "title": "Primary", "ratio": 50},
                    {"id": "right", "title": "Backup", "ratio": 50},
                ],
            },
        ],
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-tmux-session-plan"
    assert len(TOOL_SPEC) == 4
    names = {tool["name"] for tool in TOOL_SPEC}
    assert names == {
        "validate_workspace_profile",
        "compile_session_layout",
        "render_ascii_preview",
        "lint_startup_commands",
    }


def test_validate_workspace_profile_happy_path() -> None:
    result = validate_workspace_profile(_sample_profile())
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["summary"]["window_count"] == 2
    assert result["summary"]["pane_count"] == 5


def test_validate_workspace_profile_ratio_and_traversal_errors() -> None:
    bad = _sample_profile()
    bad["cwd"] = "/srv/../../etc"
    bad["windows"][0]["panes"][0]["ratio"] = 80
    result = validate_workspace_profile(bad)
    assert result["valid"] is False
    assert any("parent traversal" in e for e in result["errors"])
    assert any("sum to" in e for e in result["errors"])


def test_validate_workspace_profile_sensitive_env_warning() -> None:
    prof = _sample_profile()
    prof["env"]["API_TOKEN"] = "placeholder"
    result = validate_workspace_profile(prof)
    assert result["valid"] is True
    assert any("sensitive" in w for w in result["warnings"])


def test_compile_tmux_layout_quoting_and_flags() -> None:
    prof = _sample_profile()
    prof["windows"][1]["panes"][0]["cmd"] = "echo 'hello world'"
    out = compile_session_layout(prof, target="tmux", attach=False)
    assert out["target"] == "tmux"
    assert out["suggested_filename"] == "ops-edge.tmux.sh"
    content = out["content"]
    assert "tmux new-session -d -s" in content
    assert "tmux split-window" in content
    assert "attach-session" not in content
    assert "echo '\"'\"'hello world'\"'\"'" in content or "hello world" in content


def test_compile_zellij_kdl_layout() -> None:
    out = compile_session_layout(_sample_profile(), target="zellij")
    assert out["target"] == "zellij"
    assert out["suggested_filename"] == "ops-edge.kdl"
    content = out["content"]
    assert "layout {" in content
    assert 'tab name="monitor"' in content
    assert 'command="tail"' in content
    assert "focus=true" in content


def test_compile_strict_lint_blocks_dangerous_commands() -> None:
    prof = _sample_profile()
    prof["windows"][0]["panes"][0]["cmd"] = "rm -rf /"
    with pytest.raises(ValueError, match="Strict lint failed"):
        compile_session_layout(prof, strict_lint=True)


def test_render_ascii_preview_single_window_and_dimensions() -> None:
    out = render_ascii_preview(_sample_profile(), cols=100, rows=30, window_name="shell")
    assert out["window_count"] == 1
    preview = out["previews"][0]
    assert preview["window"] == "shell"
    assert "Primary" in preview["ascii"]
    assert "Backup" in preview["ascii"]
    assert "+" in preview["ascii"] and "-" in preview["ascii"]
    assert preview["panes"][0]["w"] + preview["panes"][1]["w"] == 100


def test_lint_startup_commands_detects_multiple_severities() -> None:
    prof = {
        "name": "risky",
        "windows": [
            {
                "name": "main",
                "panes": [
                    {"id": "p1", "cmd": "chmod 777 /srv/data"},
                    {"id": "p2", "cmd": "app --password=demo-value"},
                    {"id": "p3", "cmd": "echo $HOME_DIR"},
                ],
            }
        ],
    }
    report = lint_startup_commands(prof, fail_on_severity="HIGH")
    assert report["passed"] is False
    assert report["counts"]["HIGH"] >= 1
    assert report["counts"]["MEDIUM"] >= 1
    assert report["counts"]["LOW"] >= 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("render_ascii_preview", {"profile": _sample_profile(), "cols": 80, "rows": 24})
    assert res["session"] == "ops-edge"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    captured = json.loads(capsys.readouterr().out)
    assert captured["plugin_id"] == PLUGIN_ID
    assert len(captured["tools"]) == 4
