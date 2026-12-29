"""Unit tests for wsl-mount-matrix."""

from __future__ import annotations

import json
import pytest

from src.wsl_mount_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mount_table,
    detect_target_overlaps,
    handle_tool_call,
    main,
    render_policy_matrix,
    score_policy_posture,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-mount-matrix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_mount_table",
        "detect_target_overlaps",
        "score_policy_posture",
        "render_policy_matrix",
    }


def test_audit_mount_table_clean() -> None:
    mounts = [
        {"source": "/srv/cfg", "target": "/etc/app", "type": "bind", "mode": "ro"},
        {"source": "data_vol", "target": "/var/lib/app", "type": "volume", "mode": "rw"},
    ]
    res = audit_mount_table(mounts)
    assert res["valid"] is True
    assert res["policy_score"] == 100


def test_audit_mount_table_catches_risks() -> None:
    mounts = [
        {"source": "/mnt/e/cfg", "target": "/etc/app", "type": "bind", "mode": "rw", "follow_symlinks": True},
        {"source": "/srv/sub", "target": "/etc/app/sub", "type": "bind", "mode": "ro"},
        {"source": "/srv/dup", "target": "/etc/app", "type": "magic", "mode": "rx"},
    ]
    res = audit_mount_table(mounts)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "WRITABLE_SENSITIVE_TARGET",
        "SLOW_CROSS_OS_MOUNT",
        "UNSAFE_WRITABLE_SYMLINK_FOLLOW",
        "NESTED_MOUNT_OVERLAP",
        "DUPLICATE_MOUNT_TARGET",
        "INVALID_MOUNT_TYPE",
        "INVALID_MOUNT_MODE",
    } <= codes


def test_detect_target_overlaps() -> None:
    res = detect_target_overlaps([
        {"target": "/app"},
        {"target": "/app/data"},
        {"target": "/app"},
    ])
    assert res["has_overlaps"] is True
    assert res["exact_count"] == 1
    assert res["nested_count"] == 2


def test_score_policy_posture() -> None:
    mounts = [
        {"source": "/srv/a", "target": "/a", "type": "bind", "mode": "ro"},
        {"source": "/srv/b", "target": "/b", "type": "bind", "mode": "ro"},
    ]
    res = score_policy_posture(mounts)
    assert res["grade"] == "A"
    assert res["ro_ratio_pct"] == 100.0
    assert res["native_fs_pct"] == 100.0


def test_render_policy_matrix_formats() -> None:
    mounts = [{"source": "/srv/cfg", "target": "/cfg", "type": "bind", "mode": "ro"}]
    md = render_policy_matrix(mounts, output_format="markdown")
    assert "| Source | Target | Type | Mode | Symlinks |" in md["rendered"]
    js = render_policy_matrix(mounts, output_format="json")
    assert json.loads(js["rendered"])["mounts"][0]["mode"] == "ro"


def test_render_policy_matrix_invalid_format() -> None:
    with pytest.raises(ValueError):
        render_policy_matrix([], output_format="yaml")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("score_policy_posture", {"mounts": []})
    assert res["grade"] == "A"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
