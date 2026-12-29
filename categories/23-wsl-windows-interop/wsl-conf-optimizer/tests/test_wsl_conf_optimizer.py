"""Tests for wsl-conf-optimizer."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

import wsl_conf_optimizer as opt  # noqa: E402


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == opt.PLUGIN_ID
    assert data["slug"] == "wsl-conf-optimizer"
    assert data["category"] == "WSL 与 Windows 互操作"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True
    assert len(data) == 14


def test_analyze_wslconfig_flags_issues() -> None:
    ini = "[wsl2]\nmemory=30GB\nprocessors=24\nnetworkingMode=bogus\nunknownKey=1\n"
    res = opt.handle_tool(
        "analyze_config",
        {"content": ini, "kind": "wslconfig", "host_ram_gb": 32, "host_cores": 12},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["valid"] is False
    assert data["error_count"] >= 2
    assert data["warning_count"] >= 2


def test_analyze_wsl_conf_valid_and_info() -> None:
    ini = "[automount]\nroot=/mnt\nenabled=true\n[interop]\nenabled=true\nappendWindowsPath=true\n"
    res = opt.handle_tool("analyze_config", {"content": ini, "kind": "wsl.conf"})
    assert res["ok"] is True
    assert res["result"]["valid"] is True
    assert any(i["severity"] == "info" and i["key"] == "appendWindowsPath" for i in res["result"]["issues"])


def test_compute_memory_split_profiles() -> None:
    dev = opt.handle_tool("compute_memory_split", {"host_ram_gb": 32, "host_cores": 16, "workload": "dev"})
    ml = opt.handle_tool("compute_memory_split", {"host_ram_gb": 32, "host_cores": 16, "workload": "ml_docker"})
    assert dev["ok"] is True and ml["ok"] is True
    assert ml["result"]["vm_memory_gb"] >= dev["result"]["vm_memory_gb"]
    assert dev["result"]["vm_memory_gb"] + dev["result"]["host_reserved_gb"] == 32


def test_optimize_config_generates_diff() -> None:
    old = "[wsl2]\nmemory=8GB\nprocessors=4\n"
    res = opt.handle_tool(
        "optimize_config",
        {
            "kind": "wslconfig",
            "existing_content": old,
            "host_ram_gb": 32,
            "host_cores": 16,
            "workload": "dev",
            "networking_mode": "mirrored",
        },
    )
    assert res["ok"] is True
    out = res["result"]
    assert "networkingMode=mirrored" in out["config_text"]
    assert "--- before/wslconfig" in out["unified_diff"]
    assert out["validation"]["valid"] is True

    wsl_conf = opt.handle_tool("optimize_config", {"kind": "wsl.conf", "systemd": True, "append_windows_path": False})
    assert wsl_conf["ok"] is True
    assert "systemd=true" in wsl_conf["result"]["config_text"]


def test_errors_and_unknown_tool() -> None:
    assert opt.handle_tool("no_tool", {})["ok"] is False
    assert opt.handle_tool("analyze_config", {"content": "not_ini_without_section"})["ok"] is False
    assert opt.handle_tool("compute_memory_split", {"host_ram_gb": 2, "host_cores": 4})["ok"] is False
    assert opt.handle_tool("optimize_config", {"kind": "wsl.conf", "automount_root": "relative"})["ok"] is False


def test_main_cli(capsys) -> None:
    assert opt.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == opt.PLUGIN_ID
    assert len(listed["tools"]) == 3

    rc = opt.main([
        "--tool",
        "compute_memory_split",
        "--args",
        json.dumps({"host_ram_gb": 16, "host_cores": 8, "workload": "light"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["vm_memory_gb"] == 4
