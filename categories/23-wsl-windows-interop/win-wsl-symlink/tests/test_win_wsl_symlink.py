"""Unit tests for win-wsl-symlink."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_symlink import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_link_manifest,
    detect_link_cycles,
    export_link_summary,
    handle_tool_call,
    main,
    relativize_link_targets,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-wsl-symlink"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_link_manifest",
        "detect_link_cycles",
        "relativize_link_targets",
        "export_link_summary",
    }


def test_audit_link_manifest_clean() -> None:
    res = audit_link_manifest(
        links=[{"source": "/srv/repo/bin/tool", "target": "../shared/tool", "kind": "symlink"}],
        workspace_root="/srv/repo",
        existing_paths=["/srv/repo/shared/tool"],
    )
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_link_manifest_detects_all_issues() -> None:
    links = [
        {"source": "/srv/repo/dup", "target": "../missing", "kind": "symlink"},
        {"source": "/srv/repo/dup", "target": f"..{BS}shared", "kind": "junction", "target_type": "file"},
        {"source": "/srv/repo/mnt_link", "target": "/mnt/e/data", "kind": "symlink"},
        {"source": "/srv/repo/self", "target": "/srv/repo/self", "kind": "symlink"},
        {"source": "/srv/repo/abs", "target": "/srv/repo/docs", "kind": "symlink"},
    ]
    res = audit_link_manifest(links, workspace_root="/srv/repo", existing_paths=["/srv/repo/docs"])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "DUPLICATE_LINK_SOURCE",
        "BACKSLASH_IN_MANIFEST",
        "JUNCTION_TARGETS_FILE",
        "CROSS_FS_LINK_HOP",
        "LINK_ESCAPES_WORKSPACE",
        "LINK_SELF_LOOP",
        "ABSOLUTE_INTRA_REPO_LINK",
        "BROKEN_LINK_TARGET",
    } <= codes


def test_detect_link_cycles_multihop() -> None:
    links = [
        {"source": "/srv/repo/a", "target": "/srv/repo/b"},
        {"source": "/srv/repo/b", "target": "/srv/repo/c"},
        {"source": "/srv/repo/c", "target": "/srv/repo/a"},
    ]
    res = detect_link_cycles(links)
    assert res["has_cycles"] is True
    assert len(res["cycles"]) == 1


def test_relativize_link_targets() -> None:
    links = [
        {"source": "/srv/repo/docs/guide", "target": "/srv/repo/shared/guide"},
        {"source": "/srv/repo/ext", "target": "/opt/external"},
    ]
    res = relativize_link_targets(links, workspace_root="/srv/repo")
    assert res["converted_count"] == 1
    assert res["links"][0]["target"] == "../shared/guide"
    assert res["links"][1]["target"] == "/opt/external"


def test_export_link_summary_formats() -> None:
    links = [{"source": "/srv/repo/a", "target": "./b", "kind": "symlink"}]
    md = export_link_summary(links, output_format="markdown")
    assert "| Source | Target | Kind |" in md["rendered"]
    js = export_link_summary(links, output_format="json")
    assert json.loads(js["rendered"])["links"][0]["source"] == "/srv/repo/a"


def test_detect_link_cycles_acyclic() -> None:
    res = detect_link_cycles([{"source": "/srv/repo/a", "target": "/srv/repo/b"}])
    assert res["has_cycles"] is False


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("detect_link_cycles", {"links": []})
    assert res["has_cycles"] is False
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        export_link_summary([], output_format="yaml")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
