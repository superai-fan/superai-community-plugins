"""Unit tests for wsl_tool_shim_qa."""

from __future__ import annotations

import json
import pytest

from src.wsl_tool_shim_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_shim_order,
    detect_shim_issues,
    handle_tool_call,
    main,
    resolve_command_winners,
    suggest_path_reorder,
)

BS = chr(92)


def test_resolve_command_winners_detects_cross_os_shadow() -> None:
    res = resolve_command_winners(
        search_dirs=["/mnt/e/tools/node", "/opt/shims", "/usr/bin"],
        commands={
            "node": ["/usr/bin/node", "/mnt/e/tools/node/node.exe"],
            "python3": ["/opt/shims/python3", "/usr/bin/python3"],
        },
    )
    assert res["resolved_count"] == 2
    assert res["cross_os_shadowed"] == ["node"]
    assert res["commands"]["node"]["winner_layer"] == "wsl_mnt_drvfs"
    assert res["commands"]["node"]["cross_os_shadow"] is True
    assert res["commands"]["python3"]["winner_layer"] == "shim_dir"


def test_resolve_command_winners_prefer_exact_name() -> None:
    res = resolve_command_winners(
        search_dirs=["/mnt/e/tools/git", "/usr/bin"],
        commands={"git": ["/mnt/e/tools/git/git.exe", "/usr/bin/git"]},
        prefer_exact_name=True,
    )
    assert res["commands"]["git"]["winner"] == "/usr/bin/git"
    assert res["commands"]["git"]["cross_os_shadow"] is False


def test_resolve_command_winners_windows_backslashes_dynamic() -> None:
    win_dir = f"e:{BS}tools{BS}code"
    win_exe = f"e:{BS}tools{BS}code{BS}code.exe"
    res = resolve_command_winners(
        search_dirs=[win_dir, "/usr/bin"],
        commands={"code": [win_exe, "/usr/bin/code"]},
    )
    assert res["commands"]["code"]["winner_layer"] == "win_host"
    assert res["commands"]["code"]["winner"] == "e:/tools/code/code.exe"


def test_audit_shim_order_flags_errors_and_warnings() -> None:
    audit = audit_shim_order(
        search_dirs=["/mnt/e/tools/bin", "", "/usr/bin", "/usr/bin"],
        commands={
            "git": ["/mnt/e/tools/bin/git.exe", "/usr/bin/git"],
            "rg": ["/mnt/e/tools/bin/rg.exe"],
        },
        expected_layers={"git": "native_ext4"},
    )
    codes = {f["code"] for f in audit["findings"]}
    assert audit["status"] == "fail"
    assert audit["score"] < 70
    assert "CROSS_OS_BINARY_SHADOW" in codes
    assert "EXPECTED_LAYER_MISMATCH" in codes
    assert "NATIVE_AFTER_HOST_DIR" in codes
    assert "EMPTY_PATH_ENTRY" in codes
    assert "DUPLICATE_PATH_ENTRY" in codes
    assert "HOST_ONLY_CORE_COMMAND" in codes


def test_audit_shim_order_clean_and_allow_host() -> None:
    audit = audit_shim_order(
        search_dirs=["/opt/shims", "/usr/local/bin", "/usr/bin", "/mnt/e/tools/bin"],
        commands={
            "python": ["/opt/shims/python", "/usr/bin/python"],
            "code": ["/mnt/e/tools/bin/code.exe"],
        },
        expected_layers={"python": "shim_dir"},
        allow_host_commands=["code"],
    )
    assert audit["status"] == "pass"
    assert audit["counts"]["error"] == 0
    codes = {f["code"] for f in audit["findings"]}
    assert "HOST_ONLY_CORE_COMMAND" not in codes


def test_detect_shim_issues_cycles_and_cross_os_hops() -> None:
    res = detect_shim_issues(
        shims=[
            {"name": "self", "source": "/opt/shims/self", "target": "/opt/shims/self"},
            {"name": "a", "source": "/opt/shims/a", "target": "/opt/shims/b"},
            {"name": "b", "source": "/opt/shims/b", "target": "/opt/shims/a"},
            {"name": "node", "source": "/opt/shims/node", "target": "/mnt/e/tools/node/node.exe"},
            {"name": "dead", "source": "/opt/shims/dead", "target": "/opt/missing/dead", "exists": False},
        ],
        max_hops=2,
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "SELF_SHIM_LOOP" in codes
    assert "MULTI_HOP_SHIM_CYCLE" in codes
    assert "CROSS_OS_SHIM_HOP" in codes
    assert "BROKEN_SHIM_TARGET" in codes


def test_suggest_path_reorder_eliminates_cross_os_shadow() -> None:
    plan = suggest_path_reorder(
        search_dirs=["/mnt/e/tools/bin", "", "/usr/bin", "/opt/shims", "/usr/bin"],
        commands={
            "node": ["/mnt/e/tools/bin/node.exe", "/usr/bin/node"],
            "git": ["/mnt/e/tools/bin/git.exe", "/opt/shims/git"],
        },
    )
    assert plan["changed"] is True
    assert plan["suggested_search_dirs"] == ["/opt/shims", "/usr/bin", "/mnt/e/tools/bin"]
    assert plan["cross_os_shadows_before"] == 2
    assert plan["cross_os_shadows_after"] == 0
    assert plan["export_line"] == 'PATH="/opt/shims:/usr/bin:/mnt/e/tools/bin"'


def test_handle_tool_call_errors_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-tool-shim-qa"
    assert len(TOOL_SPEC) == 4
    dispatched = handle_tool_call(
        "suggest_path_reorder",
        {"search_dirs": ["/usr/bin", "/opt/shims"], "keep_shim_first": False},
    )
    assert dispatched["suggested_search_dirs"] == ["/usr/bin", "/opt/shims"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})
    with pytest.raises(ValueError, match="search_dirs"):
        resolve_command_winners("not-a-list", {})  # type: ignore[arg-type]
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
