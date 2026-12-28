"""Tests for superai-plugin-rollback-mgr."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_rollback_mgr as mod  # noqa: E402


def _seed_tree(base: Path, files: dict[str, str]) -> Path:
    base.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        dest = base / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    return base


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-rollback-mgr"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_snapshot_and_verify_intact_and_drift(tmp_path: Path) -> None:
    plugin_dir = _seed_tree(tmp_path / "live", {"a.txt": "hello", "sub/b.txt": "world"})
    snap_file = tmp_path / "snap.json"
    snap = mod.create_snapshot(str(plugin_dir), label="v1", snapshot_path=str(snap_file))
    assert snap["file_count"] == 2
    assert snap_file.exists()

    ok = mod.verify_snapshot(str(plugin_dir), snap)
    assert ok["status"] == "intact"
    assert ok["root_match"] is True

    (plugin_dir / "a.txt").write_text("tampered!", encoding="utf-8")
    (plugin_dir / "sub" / "b.txt").unlink()
    (plugin_dir / "extra.txt").write_text("new", encoding="utf-8")
    drift = mod.verify_snapshot(str(plugin_dir), snap)
    assert drift["status"] == "drifted"
    assert drift["missing"] == ["sub/b.txt"]
    assert drift["added"] == ["extra.txt"]
    assert drift["modified"][0]["path"] == "a.txt"


def test_tampered_manifest_root_detected(tmp_path: Path) -> None:
    plugin_dir = _seed_tree(tmp_path / "live", {"a.txt": "data"})
    snap = mod.create_snapshot(str(plugin_dir), label="v1")
    snap["digest_root"] = "0" * 64
    res = mod.verify_snapshot(str(plugin_dir), snap)
    assert res["status"] == "drifted"
    assert res["manifest_tampered"] is True
    assert res["root_match"] is False


def test_plan_upgrade_with_locks(tmp_path: Path) -> None:
    cur_dir = _seed_tree(tmp_path / "v1", {"keep.txt": "1", "mod.txt": "old", "old.txt": "bye"})
    tgt_dir = _seed_tree(tmp_path / "v2", {"keep.txt": "1", "mod.txt": "new", "add.txt": "hi"})
    cur_snap = mod.create_snapshot(str(cur_dir), label="v1")
    tgt_snap = mod.create_snapshot(str(tgt_dir), label="v2")

    plan = mod.plan_upgrade(cur_snap, tgt_snap)
    assert plan["can_proceed"] is True
    assert plan["summary"] == {"add": 1, "update": 1, "delete": 1, "keep": 1, "blocked": 0}

    locked = mod.plan_upgrade(cur_snap, tgt_snap, locked_paths=["mod.txt"])
    assert locked["can_proceed"] is False
    assert locked["summary"]["blocked"] == 1


def test_atomic_rollback_and_prune(tmp_path: Path) -> None:
    backup = _seed_tree(tmp_path / "backup", {"a.txt": "good", "sub/c.txt": "orig"})
    live = _seed_tree(tmp_path / "live", {"a.txt": "broken", "stray.txt": "junk"})
    snap = mod.create_snapshot(str(backup), label="backup-v1")

    dry = mod.apply_rollback(str(live), str(backup), snap, prune_extra=True, dry_run=True)
    assert dry["dry_run"] is True
    assert (live / "a.txt").read_text(encoding="utf-8") == "broken"
    assert (live / "stray.txt").exists()

    applied = mod.apply_rollback(str(live), str(backup), snap, prune_extra=True, dry_run=False)
    assert applied["restored_count"] == 2
    assert applied["pruned"] == ["stray.txt"]
    assert mod.verify_snapshot(str(live), snap)["status"] == "intact"


def test_rollback_rejects_traversal_and_mismatch(tmp_path: Path) -> None:
    backup = _seed_tree(tmp_path / "backup", {"a.txt": "ok"})
    live = _seed_tree(tmp_path / "live", {"a.txt": "old"})
    snap = mod.create_snapshot(str(backup), label="v1")

    (backup / "a.txt").write_text("corrupted", encoding="utf-8")
    out = mod.handle_tool("apply_rollback", {"target_dir": str(live), "backup_dir": str(backup), "snapshot": snap})
    assert out["ok"] is False
    assert "digest mismatch" in out["error"]

    evil_snap = {"files": {"../escape.txt": {"sha256": "0" * 64, "size": 1}}}
    evil = mod.handle_tool("apply_rollback", {"target_dir": str(live), "backup_dir": str(backup), "snapshot": evil_snap})
    assert evil["ok"] is False
    assert "Unsafe relative path" in evil["error"]


def test_cli_interface(tmp_path: Path, capsys) -> None:
    plugin_dir = _seed_tree(tmp_path / "pkg", {"index.txt": "v1"})
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = mod.main(["--tool", "create_snapshot", "--args", json.dumps({"target_dir": str(plugin_dir), "label": "cli"})])
    assert rc == 0
    snap_out = json.loads(capsys.readouterr().out)
    assert snap_out["ok"] is True
    assert snap_out["result"]["label"] == "cli"
