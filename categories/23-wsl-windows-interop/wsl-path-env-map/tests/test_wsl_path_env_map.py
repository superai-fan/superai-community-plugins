"""Unit tests for wsl_path_env_map."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_env_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dir_policy,
    export_xdg_env_snippet,
    handle_tool_call,
    main,
    map_tool_roots,
    resolve_xdg_layout,
)

BS = chr(92)


def test_resolve_xdg_layout_posix_and_win_slash() -> None:
    posix_res = resolve_xdg_layout("/opt/xdg", app_name="demo-cli", target="posix")
    assert posix_res["policy_status"] == "pass"
    assert posix_res["slots"]["cache"] == "/opt/xdg/cache"
    assert posix_res["app_dirs"]["data"] == "/opt/xdg/local/share/demo-cli"

    win_res = resolve_xdg_layout("/mnt/e/dev/xdg", target="win_slash")
    assert win_res["base_root"] == "e:/dev/xdg"
    assert win_res["slots"]["config"] == "e:/dev/xdg/config"


def test_resolve_xdg_layout_dynamic_backslashes() -> None:
    raw = f"e:{BS}tools{BS}xdg"
    res = resolve_xdg_layout(raw, target="posix")
    assert res["base_root"] == "/mnt/e/tools/xdg"


def test_audit_dir_policy_detects_collisions_nesting_and_drvfs() -> None:
    bs_path = f"e:{BS}cache"
    res = audit_dir_policy(
        dirs={
            "config": "/opt/xdg/config",
            "data": "/opt/xdg/config",
            "state": "/opt/xdg/config/sub",
            "cache": "/mnt/e/cache",
            "alt": bs_path,
            "rel": "relative/dir",
        }
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "DIR_COLLISION" in codes
    assert "NESTED_DIR_OVERLAP" in codes
    assert "HIGH_IO_ON_DRVFS" in codes
    assert "BACKSLASH_SEPARATOR" in codes
    assert "RELATIVE_DIR_PATH" in codes


def test_audit_dir_policy_allow_drvfs_cache_downgrades() -> None:
    res = audit_dir_policy(dirs={"cache": "/mnt/e/cache"}, allow_drvfs_cache=True)
    assert res["status"] == "pass"
    assert res["counts"]["warning"] == 0
    assert res["findings"][0]["severity"] == "info"


def test_map_tool_roots_collision_free() -> None:
    res = map_tool_roots("/opt/tools", ["node", "python", "rust", "custom-tool"])
    assert res["tool_count"] == 4
    assert res["collision_free"] is True
    assert res["tools"]["node"]["cache"] == "/opt/tools/cache/npm-cache"
    assert res["tools"]["custom-tool"]["data"] == "/opt/tools/data/custom-tool-data"


def test_export_xdg_env_snippet_safe_quoting() -> None:
    out = export_xdg_env_snippet("/opt/my xdg", app_name="my-app", include_runtime=True)
    assert out["var_count"] == 9
    assert "export XDG_CACHE_HOME='/opt/my xdg/cache'" in out["snippet"]
    assert "export MY_APP_DATA_DIR='/opt/my xdg/local/share/my-app'" in out["snippet"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="target must be one of"):
        resolve_xdg_layout("/opt/xdg", target="dos")
    with pytest.raises(ValueError, match="invalid app_name"):
        resolve_xdg_layout("/opt/xdg", app_name="bad/name")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-path-env-map"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("map_tool_roots", {"base_root": "/opt/dev", "tools": ["go"]})
    assert out["collision_free"] is True
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
