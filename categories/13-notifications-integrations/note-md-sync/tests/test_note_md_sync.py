"""Tests for note-md-sync plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import note_md_sync as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-note-md-sync"
    assert manifest["category"] == "通知与集成"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_normalize_markdown_frontmatter_and_wikilinks() -> None:
    raw = (
        "---\n"
        "title: Design Notes\n"
        "tags: [architecture, sync]\n"
        "---\n"
        "Read [[ Project  Plan | plan ]] and [[Checklist]] #ops\n"
    )
    resp = mod.handle_tool("normalize_markdown", {"content": raw, "lowercase_links": True})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["frontmatter"]["title"] == "Design Notes"
    assert "[[project-plan|plan]]" in res["normalized_content"]
    assert "[[checklist]]" in res["normalized_content"]
    assert set(res["tags"]) == {"architecture", "sync", "ops"}
    assert len(res["sha256"]) == 64


def test_plan_sync_directories_with_tmp_path(tmp_path: Path) -> None:
    local_dir = tmp_path / "local"
    remote_dir = tmp_path / "remote"
    local_dir.mkdir()
    remote_dir.mkdir()

    shared = "# Same\nContent [[Note A]]\n"
    (local_dir / "same.md").write_text(shared, encoding="utf-8")
    (remote_dir / "same.md").write_text("# Same\nContent [[ Note  A ]]\n", encoding="utf-8")
    (local_dir / "local_only.md").write_text("# Local\n", encoding="utf-8")
    (remote_dir / "remote_only.md").write_text("# Remote\n", encoding="utf-8")
    (local_dir / "both.md").write_text("# Local Edit\n", encoding="utf-8")
    (remote_dir / "both.md").write_text("# Remote Edit\n", encoding="utf-8")

    resp = mod.handle_tool(
        "plan_sync",
        {"local_dir": str(local_dir), "remote_dir": str(remote_dir), "normalize_links": True},
    )
    assert resp["ok"] is True
    by_path = {item["path"]: item["action"] for item in resp["result"]["actions"]}
    assert by_path["same.md"] == "skip"
    assert by_path["local_only.md"] == "push"
    assert by_path["remote_only.md"] == "pull"
    assert by_path["both.md"] == "conflict"


def test_plan_sync_with_base_hashes_detects_deletions() -> None:
    base_content = "# Original\n"
    base_hash = mod.handle_tool("normalize_markdown", {"content": base_content})["result"]["sha256"]
    resp = mod.handle_tool(
        "plan_sync",
        {
            "local_notes": {},
            "remote_notes": {"old.md": base_content},
            "base_hashes": {"old.md": base_hash},
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["actions"][0]["action"] == "delete_remote"


def test_resolve_conflict_union_frontmatter_and_markers() -> None:
    base = "---\ntags: [a]\n---\nLine 1\n"
    local = "---\ntags: [a, local_tag]\n---\nLine 1 local\n"
    remote = "---\ntags: [a, remote_tag]\n---\nLine 1 remote\n"

    merged = mod.handle_tool(
        "resolve_conflict",
        {"base": base, "local": local, "remote": remote, "strategy": "markers"},
    )
    assert merged["ok"] is True
    res = merged["result"]
    assert res["has_unresolved_conflicts"] is True
    assert "local_tag" in res["merged_content"]
    assert "remote_tag" in res["merged_content"]
    assert "<<<<<<< local" in res["merged_content"]

    ours = mod.handle_tool(
        "resolve_conflict",
        {"base": base, "local": local, "remote": remote, "strategy": "ours"},
    )
    assert ours["ok"] is True
    assert "Line 1 local" in ours["result"]["merged_content"]


def test_resolve_conflict_clean_three_way() -> None:
    base = "---\ntitle: V1\n---\nHello\n"
    local = "---\ntitle: V2\n---\nHello\n"
    remote = "---\ntitle: V1\n---\nHello World\n"
    resp = mod.handle_tool(
        "resolve_conflict",
        {"base": base, "local": local, "remote": remote, "strategy": "union_frontmatter"},
    )
    assert resp["ok"] is True
    assert resp["result"]["has_unresolved_conflicts"] is False
    assert "title: V2" in resp["result"]["merged_content"]
    assert "Hello World" in resp["result"]["merged_content"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("resolve_conflict", {"base": "a", "local": "b", "remote": "c", "strategy": "bad"})["ok"] is False
    assert mod.handle_tool("plan_sync", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3
