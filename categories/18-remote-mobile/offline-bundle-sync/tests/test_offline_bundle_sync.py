"""Unit tests for offline-bundle-sync."""

from __future__ import annotations

import json
import pathlib

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_tree_manifest,
    compute_delta_plan,
    estimate_transfer_time,
    handle_tool_call,
    verify_bundle_checksums,
)
from src.offline_bundle_sync import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-offline-bundle-sync"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_tree_manifest",
        "compute_delta_plan",
        "verify_bundle_checksums",
        "estimate_transfer_time",
    }


def test_build_tree_manifest_virtual_deterministic_and_globs() -> None:
    files_a = [
        {"path": "b/two.txt", "content": "beta"},
        {"path": "a/one.txt", "content": "alpha"},
        {"path": "tmp/skip.log", "content": "noise"},
    ]
    files_b = list(reversed(files_a))
    m1 = build_tree_manifest(virtual_files=files_a, exclude_globs=["tmp/*"])
    m2 = build_tree_manifest(virtual_files=files_b, exclude_globs=["tmp/*"])
    assert m1["file_count"] == 2
    assert m1["root_digest"] == m2["root_digest"]
    assert [f["path"] for f in m1["files"]] == ["a/one.txt", "b/two.txt"]


def test_build_tree_manifest_rejects_traversal() -> None:
    with pytest.raises(ValueError, match="traversal"):
        build_tree_manifest(virtual_files=[{"path": "../escape.txt", "content": "nope"}])


def test_build_and_verify_manifest_on_disk(tmp_path: pathlib.Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "readme.md").write_text("offline kit", encoding="utf-8")
    (tmp_path / "data.json").write_text('{"ok":true}', encoding="utf-8")

    manifest = build_tree_manifest(root_dir=str(tmp_path))
    assert manifest["file_count"] == 2

    ok = verify_bundle_checksums(manifest, root_dir=str(tmp_path), strict=True)
    assert ok["valid"] is True
    assert ok["verified_files"] == 2

    (tmp_path / "data.json").write_text('{"ok":null}', encoding="utf-8")
    (tmp_path / "docs" / "readme.md").write_text("offline kit v2", encoding="utf-8")
    (tmp_path / "extra.tmp").write_text("unexpected", encoding="utf-8")
    bad = verify_bundle_checksums(manifest, root_dir=str(tmp_path), strict=True)
    assert bad["valid"] is False
    assert len(bad["hash_mismatches"]) == 1
    assert len(bad["size_mismatches"]) == 1
    assert bad["extra_files"] == ["extra.tmp"]


def test_compute_delta_plan_two_way() -> None:
    src = build_tree_manifest(
        virtual_files=[
            {"path": "keep.txt", "content": "same"},
            {"path": "mod.txt", "content": "v2"},
            {"path": "new.txt", "content": "hello"},
        ]
    )
    tgt = build_tree_manifest(
        virtual_files=[
            {"path": "keep.txt", "content": "same"},
            {"path": "mod.txt", "content": "v1"},
            {"path": "old.txt", "content": "bye"},
        ]
    )
    plan = compute_delta_plan(src, tgt)
    assert plan["mode"] == "two_way"
    assert plan["has_conflicts"] is False
    assert plan["counts"]["add"] == 1
    assert plan["counts"]["update"] == 1
    assert plan["counts"]["delete"] == 1
    assert plan["counts"]["unchanged"] == 1
    assert plan["transfer_bytes"] == len("v2") + len("hello")


def test_compute_delta_plan_three_way_conflicts_and_convergence() -> None:
    base = build_tree_manifest(
        virtual_files=[
            {"path": "both_diff.txt", "content": "v0"},
            {"path": "both_same.txt", "content": "v0"},
            {"path": "del_mod.txt", "content": "v0"},
            {"path": "src_only.txt", "content": "v0"},
        ]
    )
    src = build_tree_manifest(
        virtual_files=[
            {"path": "both_diff.txt", "content": "src-v1"},
            {"path": "both_same.txt", "content": "converged"},
            {"path": "src_only.txt", "content": "src-update"},
            {"path": "dup_add.txt", "content": "src-add"},
        ]
    )
    tgt = build_tree_manifest(
        virtual_files=[
            {"path": "both_diff.txt", "content": "tgt-v1"},
            {"path": "both_same.txt", "content": "converged"},
            {"path": "del_mod.txt", "content": "tgt-edit"},
            {"path": "src_only.txt", "content": "v0"},
            {"path": "dup_add.txt", "content": "tgt-add"},
        ]
    )
    plan = compute_delta_plan(src, tgt, base_manifest=base)
    assert plan["mode"] == "three_way"
    assert plan["has_conflicts"] is True
    conflict_map = {c["path"]: c["conflict_type"] for c in plan["conflicts"]}
    assert conflict_map == {
        "both_diff.txt": "modify_modify",
        "del_mod.txt": "delete_modify",
        "dup_add.txt": "add_add_divergent",
    }
    assert plan["counts"]["convergent"] == 1
    assert plan["counts"]["update"] == 1


def test_verify_bundle_checksums_detects_tampered_root_digest() -> None:
    manifest = build_tree_manifest(virtual_files=[{"path": "a.txt", "content": "hello"}])
    manifest["root_digest"] = "0" * 64
    res = verify_bundle_checksums(manifest, content_map={"a.txt": "hello"})
    assert res["valid"] is False
    assert res["root_digest_ok"] is False


def test_estimate_transfer_time_and_comparison() -> None:
    est = estimate_transfer_time(10_485_760, profile="satcom_low", include_comparison=True)
    assert est["selected_profile"] == "satcom_low"
    assert est["estimate"]["chunk_count"] > 0
    assert est["estimate"]["total_seconds"] > est["comparison"]["lan_1g"]["wire_seconds"]
    assert "qr_chunk_stream" in est["comparison"]

    with pytest.raises(ValueError, match="non-negative"):
        estimate_transfer_time(-1)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("estimate_transfer_time", {"total_bytes": 1024, "profile": "lan_100m"})
    assert out["selected_profile"] == "lan_100m"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
