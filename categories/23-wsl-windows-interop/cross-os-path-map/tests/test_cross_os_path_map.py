"""Unit tests for cross_os_path_map."""

from __future__ import annotations

import json
import pytest

from src.cross_os_path_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mount_mappings,
    batch_translate_paths,
    export_compose_volumes,
    handle_tool_call,
    main,
    translate_mapped_path,
)

BS = chr(92)


SAMPLE_MAPS = [
    {"host": "e:/workspace/app", "wsl": "/opt/app", "container": "/workspace", "mode": "rw"},
    {"host": "e:/workspace/app/config", "wsl": "/opt/app/config", "container": "/etc/app", "mode": "ro"},
]


def test_translate_mapped_path_longest_prefix_and_backslashes() -> None:
    win_p = f"e:{BS}workspace{BS}app{BS}config{BS}settings.json"
    res = translate_mapped_path(win_p, "host", SAMPLE_MAPS)
    assert res["mapped"] is True
    assert res["container"] == "/etc/app/settings.json"
    assert res["wsl"] == "/opt/app/config/settings.json"
    assert res["mode"] == "ro"


def test_translate_mapped_path_unmapped() -> None:
    res = translate_mapped_path("/unrelated/file.txt", "container", SAMPLE_MAPS)
    assert res["mapped"] is False
    assert res["host"] is None


def test_audit_mount_mappings_flags_collisions_nested_and_drvfs() -> None:
    rep = audit_mount_mappings(
        [
            {"host": "e:/app", "wsl": "/mnt/e/app", "container": "/work"},
            {"host": "e:/app/sub", "wsl": "/mnt/e/app/sub", "container": "/work"},
            {"host": "rel/path", "wsl": "/opt/x", "container": "/x"},
        ]
    )
    codes = {f["code"] for f in rep["findings"]}
    assert rep["status"] == "fail"
    assert "DUPLICATE_LAYER_ROOT" in codes
    assert "NESTED_MOUNT_OVERLAP" in codes
    assert "DRVFS_BIND_MOUNT" in codes
    assert "RELATIVE_MOUNT_ROOT" in codes


def test_audit_mount_mappings_clean() -> None:
    rep = audit_mount_mappings(
        [
            {"host": "e:/app", "wsl": "/opt/app", "container": "/app"},
            {"host": "e:/data", "wsl": "/opt/data", "container": "/data", "mode": "ro"},
        ]
    )
    assert rep["status"] == "pass"
    assert rep["score"] == 100


def test_batch_translate_paths() -> None:
    out = batch_translate_paths(
        ["/workspace/src/a.py", "/missing/b.py"],
        from_layer="container",
        to_layer="wsl",
        mappings=SAMPLE_MAPS,
    )
    assert out["mapped_count"] == 1
    assert out["unmapped_count"] == 1
    assert out["translated"][0]["output"] == "/opt/app/src/a.py"


def test_export_compose_volumes() -> None:
    out = export_compose_volumes(SAMPLE_MAPS, source_layer="wsl")
    assert out["volume_count"] == 2
    assert out["volumes"][0] == "/opt/app:/workspace:rw"
    assert out["volumes"][1] == "/opt/app/config:/etc/app:ro"
    assert "volumes:" in out["yaml"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="from_layer"):
        translate_mapped_path("/a", "mars", SAMPLE_MAPS)
    with pytest.raises(ValueError, match="invalid mode"):
        audit_mount_mappings([{"host": "e:/a", "wsl": "/opt/a", "container": "/a", "mode": "rx"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-path-map"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("export_compose_volumes", {"mappings": SAMPLE_MAPS[:1]})
    assert out["volume_count"] == 1
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
