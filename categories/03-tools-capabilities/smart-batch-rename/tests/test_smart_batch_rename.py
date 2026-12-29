"""Tests for smart-batch-rename plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import smart_batch_rename as mod


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(data) == 14
    assert data["id"] == mod.PLUGIN_ID == "superai-smart-batch-rename"
    assert data["category"] == "工具与能力"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True


def test_plan_template_counter_date() -> None:
    res = mod.handle_tool(
        "plan_batch_rename",
        {
            "files": ["photos/IMG_02.JPG", "photos/IMG_01.JPG"],
            "template": "{parent}_{date}_{index:03d}{ext}",
            "case": "lower",
            "date": "2026-05-01",
        },
    )
    assert res["ok"] is True
    plan = res["result"]
    assert plan["dry_run"] is True
    assert plan["validation"]["safe"] is True
    targets = [op["target"] for op in plan["operations"]]
    assert targets == ["photos/photos_2026-05-01_001.jpg", "photos/photos_2026-05-01_002.jpg"]
    assert len(plan["undo_plan"]) == 2
    assert plan["undo_plan"][0]["source"] == "photos/photos_2026-05-01_002.jpg"


def test_regex_and_slug_transform() -> None:
    res = mod.handle_tool(
        "plan_batch_rename",
        {
            "files": ["Draft_Report (v1).txt", "Draft_Notes (v2).txt"],
            "regex_pattern": r"\s*\(v\d+\)",
            "regex_replace": "",
            "template": "{name}{ext}",
            "case": "slug",
        },
    )
    assert res["ok"] is True
    targets = [op["target"] for op in res["result"]["operations"]]
    assert targets == ["draft-notes.txt", "draft-report.txt"]


def test_collision_and_reserved_name_detection() -> None:
    res = mod.handle_tool(
        "plan_batch_rename",
        {
            "files": ["a.txt", "b.txt"],
            "template": "same.txt",
        },
    )
    assert res["ok"] is True
    val = res["result"]["validation"]
    assert val["safe"] is False
    assert len(val["collisions"]) == 1

    bad = mod.handle_tool(
        "validate_rename_plan",
        {
            "operations": [
                {"source": "ok.txt", "target": "CON.txt"},
                {"source": "x.txt", "target": "../escape.txt"},
            ]
        },
    )
    assert bad["ok"] is True
    assert bad["result"]["safe"] is False
    assert len(bad["result"]["invalid_targets"]) == 2


def test_directory_scan_read_only(tmp_path: Path) -> None:
    (tmp_path / "b.md").write_text("b", encoding="utf-8")
    (tmp_path / "a.md").write_text("a", encoding="utf-8")
    res = mod.handle_tool(
        "plan_batch_rename",
        {"directory": str(tmp_path), "template": "doc_{index:02d}{ext}"},
    )
    assert res["ok"] is True
    assert [op["target"] for op in res["result"]["operations"]] == ["doc_01.md", "doc_02.md"]
    # Original files must remain untouched
    assert (tmp_path / "a.md").exists()
    assert (tmp_path / "b.md").exists()


def test_undo_plan_and_errors() -> None:
    undo = mod.handle_tool(
        "build_undo_plan",
        {"operations": [{"source": "old.txt", "target": "new.txt"}, {"source": "same.txt", "target": "same.txt"}]},
    )
    assert undo["ok"] is True
    assert undo["result"]["count"] == 1
    assert undo["result"]["undo_operations"] == [{"source": "new.txt", "target": "old.txt"}]

    assert mod.handle_tool("plan_batch_rename", {"files": ["a.txt"], "step": 0})["ok"] is False
    assert mod.handle_tool("plan_batch_rename", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    code = mod.main([
        "--tool", "plan_batch_rename",
        "--args", json.dumps({"files": ["x.png", "y.png"], "template": "img_{index:02d}{ext}"}),
    ])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "x.png -> img_01.png" in out["result"]["diff"]
