"""Tests for remote-sync-plan."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import remote_sync_plan as mod  # noqa: E402


def test_manifest_fields() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-remote-sync-plan"
    assert manifest["category"] == "远程与移动端"
    assert manifest["execution_mode"] == "local_bridge"


def test_plan_delta_sync_classifies_all_actions() -> None:
    src = [
        {"path": "docs/keep.md", "size": 100, "sha256": "aaa"},
        {"path": "docs/mod.md", "size": 4096, "sha256": "bbb"},
        {"path": "docs/new.bin", "size": 1024 * 512, "sha256": "ccc"},
        {"path": "tmp/skip.log", "size": 999, "sha256": "ddd"},
    ]
    dst = [
        {"path": "docs/keep.md", "size": 100, "sha256": "aaa"},
        {"path": "docs/mod.md", "size": 2048, "sha256": "old"},
        {"path": "docs/stale.txt", "size": 50, "sha256": "zzz"},
    ]
    res = mod.handle_tool(
        "plan_delta_sync",
        {
            "source_manifest": src,
            "target_manifest": dst,
            "exclude_globs": ["tmp/*"],
            "delete_extra": True,
            "bandwidth_kbps": 1024,
            "chunk_size_kb": 256,
            "resume_state": {"docs/new.bin": [0]},
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["dry_run"] is True
    assert data["counts"] == {"upload": 0, "update": 1, "resume": 1, "skip": 1, "delete": 1}
    assert data["transfer_bytes"] == 4096 + 1024 * 256
    assert data["eta_seconds"] > 0


def test_build_rollback_manifest() -> None:
    src = [{"path": "a.txt", "size": 100, "sha256": "new-a"}, {"path": "b.txt", "size": 50, "sha256": "new-b"}]
    dst = [{"path": "a.txt", "size": 80, "sha256": "old-a"}, {"path": "c.txt", "size": 40, "sha256": "old-c"}]
    plan = mod.plan_delta_sync(src, dst, delete_extra=True)
    rb = mod.handle_tool("build_rollback_manifest", {"plan": plan, "previous_target_manifest": dst})
    assert rb["ok"] is True
    steps = {s["path"]: s["rollback"] for s in rb["result"]["steps"]}
    assert steps == {"a.txt": "restore_previous", "b.txt": "remove_created", "c.txt": "recreate_deleted"}
    assert rb["result"]["restore_bytes"] == 120


def test_estimate_resume_chunks_partial() -> None:
    res = mod.handle_tool(
        "estimate_resume_chunks",
        {"file_size_bytes": 1024 * 1000, "chunk_size_kb": 256, "completed_indices": [0, 2], "bandwidth_kbps": 2000},
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["total_chunks"] == 4
    assert d["completed_chunks"] == 2
    assert d["remaining_chunks"] == 2
    assert d["completion_pct"] > 50.0


def test_build_directory_manifest_real_tmp(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "beta.txt").write_text("world", encoding="utf-8")
    (tmp_path / ".hidden").write_text("skip", encoding="utf-8")
    res = mod.handle_tool("build_directory_manifest", {"root_dir": str(tmp_path)})
    assert res["ok"] is True
    paths = [e["path"] for e in res["result"]["entries"]]
    assert paths == ["alpha.txt", "sub/beta.txt"]
    assert len(res["result"]["entries"][0]["sha256"]) == 64


def test_rejects_traversal_and_invalid_bandwidth() -> None:
    bad_path = mod.handle_tool(
        "plan_delta_sync",
        {"source_manifest": [{"path": "../escape", "size": 1, "sha256": "x"}], "target_manifest": []},
    )
    assert bad_path["ok"] is False

    bad_bw = mod.handle_tool("estimate_resume_chunks", {"file_size_bytes": 10, "bandwidth_kbps": 0})
    assert bad_bw["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "missing", "--args", "{}"]) == 1
