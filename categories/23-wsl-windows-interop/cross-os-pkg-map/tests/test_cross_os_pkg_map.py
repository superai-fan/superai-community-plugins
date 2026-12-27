"""Unit tests for cross-os-pkg-map."""

from __future__ import annotations

import json
import pytest

from src.cross_os_pkg_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_package_parity,
    export_install_manifest,
    handle_tool_call,
    main,
    map_packages,
    render_parity_table,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cross-os-pkg-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "map_packages",
        "audit_package_parity",
        "render_parity_table",
        "export_install_manifest",
    }


def test_map_packages_builtin_and_custom() -> None:
    res = map_packages(
        ["git", "fd", "custom-cli"],
        custom_map={"custom-cli": {"apt": "ccli", "winget": "Acme.CCLI", "brew": "ccli"}},
    )
    assert res["mapped_count"] == 3
    by_tool = {r["tool"]: r for r in res["mappings"]}
    assert by_tool["fd"]["apt"] == "fd-find"
    assert by_tool["custom-cli"]["winget"] == "Acme.CCLI"


def test_audit_package_parity_flags_issues() -> None:
    res = audit_package_parity(["git", "git", "tmux", "nonexistent"])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {"DUPLICATE_TOOL", "PARTIAL_PLATFORM_COVERAGE", "UNMAPPED_TOOL"} <= codes


def test_audit_package_parity_full() -> None:
    res = audit_package_parity(["git", "jq", "fzf"])
    assert res["valid"] is True
    assert res["parity_pct"] == 100.0


def test_render_parity_table_formats() -> None:
    md = render_parity_table(["git", "ripgrep"], output_format="markdown")
    assert "| Tool | APT | Winget | Brew | Caveat |" in md["rendered"]
    assert "BurntSushi.ripgrep.MSVC" in md["rendered"]

    js = render_parity_table(["git"], output_format="json")
    assert json.loads(js["rendered"])["mapped_count"] == 1


def test_export_install_manifest() -> None:
    js = export_install_manifest(["git", "tmux", "jq"], manager="winget", output_format="json")
    assert js["package_count"] == 2
    assert js["skipped"] == ["tmux"]

    md = export_install_manifest(["git", "tmux"], manager="apt", output_format="markdown")
    assert "# APT Install Checklist" in md["rendered"]


def test_export_install_manifest_invalid_manager() -> None:
    with pytest.raises(ValueError):
        export_install_manifest(["git"], manager="pacman")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("map_packages", {"tools": ["git"]})
    assert res["mapped_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
