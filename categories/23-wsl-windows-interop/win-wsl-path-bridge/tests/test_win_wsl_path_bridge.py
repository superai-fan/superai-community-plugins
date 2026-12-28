"""Tests for win-wsl-path-bridge."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import win_wsl_path_bridge as bridge  # noqa: E402


def _win(drive: str, *parts: str) -> str:
    return f"{drive}:" + "\\" + "\\".join(parts)


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == bridge.PLUGIN_ID
    assert data["slug"] == "win-wsl-path-bridge"
    assert data["category"] == "WSL 与 Windows 互操作"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    assert len(data) == 14


def test_windows_to_wsl_and_back() -> None:
    sample = _win("E", "projects", "My Demo", "app.py")
    res_wsl = bridge.handle_tool(
        "convert_path",
        {"path": sample, "target": "wsl", "shell_escape": "posix"},
    )
    assert res_wsl["ok"] is True
    assert res_wsl["result"]["converted"] == "/mnt/e/projects/My Demo/app.py"
    assert res_wsl["result"]["escaped"] == "'/mnt/e/projects/My Demo/app.py'"

    res_win = bridge.handle_tool(
        "convert_path",
        {"path": "/mnt/e/projects/My Demo/app.py", "target": "windows", "windows_style": "backslash"},
    )
    assert res_win["ok"] is True
    assert res_win["result"]["converted"] == sample


def test_unc_conversions() -> None:
    native = "/opt/service/config.yaml"
    r1 = bridge.handle_tool(
        "convert_path",
        {"path": native, "target": "unc_wsl_localhost", "distro": "Debian"},
    )
    assert r1["ok"] is True
    assert r1["result"]["converted"] == r"\\wsl.localhost\Debian\opt\service\config.yaml"

    r2 = bridge.handle_tool(
        "convert_path",
        {"path": r1["result"]["converted"], "target": "wsl"},
    )
    assert r2["ok"] is True
    assert r2["result"]["converted"] == native

    r3 = bridge.handle_tool(
        "convert_path",
        {"path": _win("D", "work", "data"), "target": "unc_wsl_dollar", "distro": "Ubuntu"},
    )
    assert r3["ok"] is True
    assert r3["result"]["converted"] == r"\\wsl$\Ubuntu\mnt\d\work\data"


def test_batch_convert_collect_and_strict() -> None:
    paths = [_win("E", "a"), "relative/file.txt", "/mnt/f/b"]
    res_collect = bridge.handle_tool(
        "batch_convert_paths",
        {"paths": paths, "target": "unc_wsl_localhost", "on_error": "collect"},
    )
    assert res_collect["ok"] is True
    assert res_collect["result"]["converted_count"] == 2
    assert res_collect["result"]["failed_count"] == 1

    res_strict = bridge.handle_tool(
        "batch_convert_paths",
        {"paths": paths, "target": "unc_wsl_localhost", "on_error": "strict"},
    )
    assert res_strict["ok"] is False


def test_lint_paths_detects_hazards() -> None:
    sample_paths = [
        "/opt/repo/CON.txt",
        "/opt/repo/bad*name?.py",
        "/opt/repo/trailing.",
        "/opt/repo/Readme.md",
        "/opt/repo/README.md",
        "/opt/repo/" + "a" * 30,
    ]
    res = bridge.handle_tool("lint_paths", {"paths": sample_paths, "max_length": 32})
    assert res["ok"] is True
    codes = {i["code"] for i in res["result"]["issues"]}
    assert "reserved_windows_name" in codes
    assert "invalid_windows_char" in codes
    assert "trailing_space_or_dot" in codes
    assert "case_collision" in codes
    assert "path_too_long" in codes
    assert res["result"]["ok"] is False


def test_error_handling_and_unknown_tool() -> None:
    assert bridge.handle_tool("no_such_tool", {})["ok"] is False
    assert bridge.handle_tool("convert_path", {"path": ""})["ok"] is False
    assert bridge.handle_tool("convert_path", {"path": "/mnt/e/x", "target": "bogus"})["ok"] is False
    assert bridge.handle_tool("convert_path", {"path": "x\x00y", "target": "wsl"})["ok"] is False


def test_main_cli(capsys) -> None:
    rc_list = bridge.main(["--list-tools"])
    assert rc_list == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == bridge.PLUGIN_ID
    assert len(payload["tools"]) == 3

    rc_call = bridge.main([
        "--tool",
        "convert_path",
        "--args",
        json.dumps({"path": "/mnt/e/dev", "target": "windows", "windows_style": "slash"}),
    ])
    assert rc_call == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["converted"] == "E:/dev"
