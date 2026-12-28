"""Unit tests for win_wsl_perm_qa."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_perm_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_automount_options,
    audit_mode_manifest,
    compute_effective_modes,
    handle_tool_call,
    main,
    recommend_automount_snippet,
)


def test_compute_effective_modes_safe_defaults() -> None:
    res = compute_effective_modes("022", "133", "022")
    assert res["effective_file_mode"] == "0644"
    assert res["effective_file_symbolic"] == "rw-r--r--"
    assert res["effective_dir_mode"] == "0755"
    assert res["effective_dir_symbolic"] == "rwxr-xr-x"
    assert res["file_world_writable"] is False


def test_audit_automount_options_flags_permissive_and_missing_metadata() -> None:
    res = audit_automount_options("umask=000,fmask=000,fmask=000,case=force")
    codes = {f["code"] for f in res["findings"]}
    assert "METADATA_FLAG_MISSING" in codes
    assert "DUPLICATE_MOUNT_OPTION" in codes
    assert "WORLD_WRITABLE_FILE_MASK" in codes
    assert "CASE_FORCE_CAUTION" in codes


def test_audit_automount_options_clean() -> None:
    res = audit_automount_options("metadata,umask=022,fmask=133,dmask=022,case=dir")
    assert res["status"] == "pass"
    assert res["score"] == 100


def test_audit_mode_manifest_flags_risks() -> None:
    res = audit_mode_manifest(
        [
            {"path": "data/open.txt", "mode": "0777"},
            {"path": "certs/service.key", "mode": "0644"},
            {"path": "bin/start.sh", "mode": "0644"},
            {"path": "locked/", "mode": "0644", "type": "dir"},
        ]
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "MODE_0777" in codes
    assert "SENSITIVE_FILE_OPEN_MODE" in codes
    assert "SCRIPT_MISSING_EXEC_BIT" in codes
    assert "DIR_NOT_TRAVERSABLE" in codes


def test_audit_mode_manifest_clean() -> None:
    res = audit_mode_manifest(
        [
            {"path": "bin/start.sh", "mode": "0755"},
            {"path": "certs/service.key", "mode": "0600"},
            {"path": "app/", "mode": "0755", "type": "dir"},
        ]
    )
    assert res["status"] == "pass"
    assert res["score"] == 100


def test_recommend_automount_snippet() -> None:
    out = recommend_automount_snippet(case_mode="dir")
    assert out["audit_status"] == "pass"
    assert out["audit_score"] == 100
    assert "[automount]" in out["snippet"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="invalid octal"):
        compute_effective_modes(umask="999")
    with pytest.raises(ValueError, match="case_mode"):
        recommend_automount_snippet(case_mode="chaos")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-perm-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_effective_modes", {"umask": "022", "fmask": "133", "dmask": "022"})
    assert out["effective_file_mode"] == "0644"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
