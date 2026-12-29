"""Unit tests for wsl_path_env_chk."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_env_chk import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_python_env,
    compare_py_envs,
    detect_stdlib_shadows,
    handle_tool_call,
    main,
    suggest_clean_pythonpath,
)

BS = chr(92)


def test_audit_python_env_clean_wsl() -> None:
    res = audit_python_env(
        runtime_os="wsl",
        venv_path="/opt/venvs/proj",
        python_path=["/opt/proj/src"],
        sys_path=["/opt/proj/src", "/usr/lib/python3.12"],
        local_modules=["my_helper.py"],
    )
    assert res["status"] == "pass"
    assert res["score"] == 100


def test_audit_python_env_flags_contamination_and_shadows() -> None:
    win_path = f"e:{BS}proj{BS}src"
    res = audit_python_env(
        runtime_os="wsl",
        venv_path="/mnt/e/proj/venv/Scripts",
        python_path=[win_path, "", "/mnt/e/lib", "/mnt/e/lib"],
        local_modules=["json.py", "custom.py"],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "VENV_ON_DRVFS" in codes
    assert "VENV_LAYOUT_MISMATCH" in codes
    assert "CROSS_OS_PATH_LEAK" in codes
    assert "EMPTY_PATH_ENTRY" in codes
    assert "DRVFS_IMPORT_PATH" in codes
    assert "DUPLICATE_PATH_ENTRY" in codes
    assert "STDLIB_MODULE_SHADOW" in codes


def test_detect_stdlib_shadows() -> None:
    rep = detect_stdlib_shadows(["json.py", "typing", "app_core.py", "__init__.py"])
    assert rep["status"] == "fail"
    assert rep["shadow_count"] == 2
    assert rep["safe"] == ["app_core.py"]


def test_compare_py_envs_shared_venv_and_version_mismatch() -> None:
    rep = compare_py_envs(
        {"runtime_os": "wsl", "python_version": "3.11.9", "venv_path": "/opt/shared/venv"},
        {"runtime_os": "windows", "python_version": "3.12.4", "venv_path": "/opt/shared/venv"},
    )
    codes = {i["code"] for i in rep["issues"]}
    assert rep["status"] == "fail"
    assert "PYTHON_MINOR_MISMATCH" in codes
    assert "SHARED_VENV_ACROSS_OS" in codes


def test_compare_py_envs_clean_patch_drift() -> None:
    rep = compare_py_envs(
        {"runtime_os": "wsl", "python_version": "3.12.4", "venv_path": "/opt/venvs/app"},
        {"runtime_os": "windows", "python_version": "3.12.14", "venv_path": "e:/venvs/app"},
    )
    assert rep["status"] == "pass"
    assert rep["issues"][0]["code"] == "PYTHON_PATCH_DRIFT"


def test_suggest_clean_pythonpath_native_first() -> None:
    out = suggest_clean_pythonpath(
        ["/mnt/e/shared", "", "e:/bad", "rel/path", "/opt/app/src", "/opt/app/src"],
        runtime_os="wsl",
    )
    assert out["entries"] == ["/opt/app/src", "/mnt/e/shared"]
    assert out["value"] == "/opt/app/src:/mnt/e/shared"
    assert len(out["dropped"]) == 4


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="runtime_os must be one of"):
        audit_python_env(runtime_os="freebsd")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-path-env-chk"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("detect_stdlib_shadows", {"modules": ["ok_mod.py"]})
    assert out["status"] == "pass"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
