"""Unit tests for win-shortcut-plan."""

from __future__ import annotations

import json
import pytest

from src.win_shortcut_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_launchers,
    build_windows_metadata,
    handle_tool_call,
    main,
    render_desktop_entries,
    render_posix_aliases,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-shortcut-plan"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_launchers",
        "render_posix_aliases",
        "render_desktop_entries",
        "build_windows_metadata",
    }


def test_audit_launchers_valid_set() -> None:
    result = audit_launchers([
        {
            "name": "proj-dev",
            "target_os": "wsl",
            "command": "python3 -m http.server 8000",
            "working_dir": "/srv/projects/web",
            "hotkey": "Ctrl+Alt+P",
        },
        {
            "name": "docs-app",
            "target_os": "windows",
            "target_path": "e:/tools/docs-viewer",
            "hotkey": "Ctrl+Shift+D",
        },
    ])
    assert result["valid"] is True
    assert result["hygiene_score"] == 100


def test_audit_launchers_detects_conflicts_and_reserved() -> None:
    result = audit_launchers([
        {"name": "cd", "target_os": "wsl", "command": "echo hi"},
        {"name": "bad name!", "target_os": "linux", "command": ""},
        {"name": "dup", "target_os": "both", "command": "echo 1", "hotkey": "Alt+Ctrl+K"},
        {"name": "dup", "target_os": "both", "command": "echo 2", "hotkey": "Ctrl+Alt+K"},
        {"name": "mnt-job", "target_os": "wsl", "command": "make", "working_dir": "/mnt/e/proj"},
    ])
    assert result["valid"] is False
    codes = {f["code"] for f in result["findings"]}
    assert "RESERVED_SHELL_NAME" in codes
    assert "INVALID_LAUNCHER_NAME" in codes
    assert "INVALID_TARGET_OS" in codes
    assert "MISSING_COMMAND" in codes
    assert "DUPLICATE_LAUNCHER_NAME" in codes
    assert "HOTKEY_COLLISION" in codes
    assert "MNT_WORKDIR_LATENCY" in codes


def test_audit_launchers_risky_command_and_bad_hotkey() -> None:
    result = audit_launchers([
        {
            "name": "unsafe",
            "target_os": "wsl",
            "command": "echo hi | sh",
            "hotkey": "JustAKey",
            "window_style": "fullscreen",
        }
    ])
    codes = {f["code"] for f in result["findings"]}
    assert "RISKY_COMMAND_PATTERN" in codes
    assert "INVALID_HOTKEY" in codes
    assert "INVALID_WINDOW_STYLE" in codes


def test_render_posix_aliases_quotes_and_functions() -> None:
    res = render_posix_aliases([
        {
            "name": "api-start",
            "target_os": "wsl",
            "command": "python3 app.py",
            "args": ["--mode", "it's ok"],
            "working_dir": "/srv/projects/api",
        },
        {
            "name": "win-only",
            "target_os": "windows",
            "command": "e:/tools/app",
        },
        {
            "name": "simple",
            "target_os": "both",
            "command": "ls -la",
        },
    ])
    assert res["rendered_count"] == 2
    assert "win-only" in res["skipped"]
    assert "alias api-start='api_start'" in res["script"]
    assert "api_start() {" in res["script"]
    assert "'it'\"'\"'s ok'" in res["script"]
    assert "alias simple='ls -la'" in res["script"]


def test_render_desktop_entries_generates_xdg_files() -> None:
    res = render_desktop_entries(
        [
            {
                "name": "code-hub",
                "display_name": "Code Hub",
                "description": "Line1\nLine2",
                "target_os": "wsl",
                "command": "/usr/bin/editor",
                "working_dir": "/srv/projects/hub",
                "icon": "/opt/icons/hub.png",
                "terminal": False,
                "categories": ["Development", "IDE"],
            },
            {"name": "skip-win", "target_os": "windows", "command": "e:/app"},
        ],
        vendor_prefix="acme",
    )
    assert res["entry_count"] == 1
    entry = res["entries"][0]
    assert entry["filename"] == "acme-code-hub.desktop"
    assert "[Desktop Entry]" in entry["content"]
    assert "Comment=Line1 Line2" in entry["content"]
    assert "Path=/srv/projects/hub" in entry["content"]


def test_build_windows_metadata_normalizes_to_forward_slashes() -> None:
    win_target = f"e:{BS}tools{BS}viewer"
    res = build_windows_metadata([
        {
            "name": "viewer",
            "target_os": "windows",
            "target_path": win_target,
            "working_dir": "/mnt/e/workspace/docs",
            "hotkey": "Shift+Ctrl+V",
            "window_style": "maximized",
        },
        {"name": "wsl-only", "target_os": "wsl", "command": "htop"},
    ])
    assert res["shortcut_count"] == 1
    sc = res["shortcuts"][0]
    assert sc["target_path"] == "e:/tools/viewer"
    assert sc["working_dir"] == "e:/workspace/docs"
    assert sc["hotkey"] == "Ctrl+Shift+V"
    assert BS not in json.dumps(res)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_windows_metadata", {"launchers": [{"name": "ok", "target_path": "e:/ok"}]})
    assert res["shortcut_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
