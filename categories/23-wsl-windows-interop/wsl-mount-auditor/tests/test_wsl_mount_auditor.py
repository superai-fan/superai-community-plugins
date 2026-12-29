"""Unit tests for wsl-mount-auditor."""

from __future__ import annotations

import json
import pytest

from src.wsl_mount_auditor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mount_options,
    handle_tool_call,
    main,
    parse_fstab_text,
    render_mount_templates,
    simulate_effective_perms,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-mount-auditor"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_mount_options",
        "parse_fstab_text",
        "simulate_effective_perms",
        "render_mount_templates",
    }


def test_audit_mount_options_healthy() -> None:
    res = audit_mount_options("metadata,umask=022,fmask=133,case=off,noatime,uid=1000,gid=1000")
    assert res["valid"] is True
    assert res["policy_score"] == 100


def test_audit_mount_options_flags_bad_masks_and_missing_metadata() -> None:
    res = audit_mount_options("umask=000,fmask=999,case=weird,unknownopt,uid=abc,noatime,noatime")
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "METADATA_DISABLED" in codes
    assert "WORLD_WRITABLE_MASK" in codes
    assert "ZERO_UMASK" in codes
    assert "INVALID_OCTAL_MASK" in codes
    assert "INVALID_CASE_MODE" in codes
    assert "UNKNOWN_MOUNT_OPTION" in codes
    assert "DUPLICATE_OPTION" in codes
    assert "INVALID_UID" in codes


def test_parse_fstab_text_valid_and_conflicts() -> None:
    text = (
        "# comment\n"
        "e:/ /mnt/e drvfs metadata,umask=022,fmask=133,noatime 0 0\n"
        "f:/ /mnt/e drvfs umask=000 0 0\n"
        "badline only_two\n"
        "g:/ relative/path drvfs metadata 0 0\n"
    )
    res = parse_fstab_text(text)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "DUPLICATE_MOUNT_POINT" in codes
    assert "MALFORMED_FSTAB_LINE" in codes
    assert "RELATIVE_MOUNT_POINT" in codes
    assert "ZERO_UMASK" in codes


def test_simulate_effective_perms_standard_and_permissive() -> None:
    std = simulate_effective_perms(umask="022", fmask="133", dmask="022")
    assert std["effective_file_mode"] == "644"
    assert std["effective_dir_mode"] == "755"
    assert std["file_world_writable"] is False
    assert std["file_world_executable"] is False

    safe = simulate_effective_perms(umask="027", fmask="137", dmask="027")
    assert safe["effective_file_mode"] == "640"
    assert safe["effective_dir_mode"] == "750"


def test_simulate_effective_perms_invalid_octal() -> None:
    with pytest.raises(ValueError):
        simulate_effective_perms(umask="888")


def test_render_mount_templates_forward_slashes() -> None:
    res = render_mount_templates(
        [
            {"drive": "e", "metadata": True, "umask": "022", "fmask": "133", "case": "off", "noatime": True},
            {"drive": "f", "mount_point": "/mnt/data", "metadata": True, "umask": "027"},
        ],
        root_prefix="/mnt/",
    )
    assert res["mount_count"] == 2
    assert "[automount]" in res["wsl_conf"]
    assert "e:/ /mnt/e drvfs metadata,umask=022,fmask=133,case=off,noatime 0 0" in res["fstab"]
    assert "f:/ /mnt/data drvfs metadata,umask=027,noatime 0 0" in res["fstab"]
    assert chr(92) not in res["fstab"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("simulate_effective_perms", {"umask": "022"})
    assert res["effective_dir_mode"] == "755"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
