"""Tests for ascii-canvas-studio plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ascii_canvas_studio as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ascii-canvas-studio"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_cjk_display_width_and_alignment() -> None:
    assert mod.display_width("abc") == 3
    assert mod.display_width("中文") == 4
    assert mod.display_width("A中B") == 4
    tbl = mod.render_table(
        headers=["模块", "Status", "Ms"],
        rows=[["解析器", "OK", "12"], ["Render", "PASS", "8"]],
        alignments=["left", "center", "right"],
        style="unicode",
    )
    lines = tbl["text"].splitlines()
    # Every line in the rendered Unicode box table must have identical display width.
    widths = {mod.display_width(ln) for ln in lines}
    assert len(widths) == 1


def test_table_markdown_and_ascii_styles() -> None:
    md = mod.render_table(["Name", "Val"], [["Alpha", 1]], alignments=["left", "right"], style="markdown")
    assert "--: |" in md["text"] and "| ----- |" in md["text"]

    asc = mod.render_table(["A", "B"], [["long text wrapped cleanly", "x"]], style="ascii", max_col_width=10)
    assert "+" in asc["text"] and "|" in asc["text"]


def test_box_flowchart_horizontal_and_vertical() -> None:
    h = mod.render_box_flowchart(["输入", "处理", "输出"], direction="horizontal", style="unicode", title="Pipeline")
    assert "Pipeline" in h["text"]
    assert "─►" in h["text"]

    v = mod.render_box_flowchart(
        [{"label": "Step 1", "detail": "Init"}, {"label": "Step 2"}],
        direction="vertical",
        style="ascii",
    )
    assert "->" not in v["text"]
    assert "\nv" in v["text"] or " v" in v["text"]


def test_sparkline_bars_and_progress() -> None:
    res = mod.render_sparkline_bars(
        values=[1, 4, 2, 8, 5],
        labels=["Mon", "Tue", "Wed", "Thu", "Fri"],
        progress_items=[{"label": "Build", "percent": 75.0}],
        bar_width=12,
        title="Metrics",
    )
    assert "Sparkline:" in res["text"]
    assert "75.0%" in res["text"]
    assert len(res["sparkline"]) == 5


def test_render_tree_with_depth_limit() -> None:
    tree = {
        "name": "root",
        "children": [
            {"name": "src", "note": "code", "children": [{"name": "a.py"}, {"name": "b.py"}]},
            {"name": "README.md"},
        ],
    }
    full = mod.render_tree(tree, style="unicode")
    assert full["node_count"] == 5
    assert "├──" in full["text"] and "└──" in full["text"]

    capped = mod.render_tree(tree, style="ascii", max_depth=1)
    assert "... (2 more)" in capped["text"]


def test_render_gantt_with_milestone() -> None:
    tasks = [
        {"name": "设计", "start": 0, "end": 4},
        {"name": "开发", "start": 3, "end": 9},
        {"name": "发布", "start": 10, "milestone": True},
    ]
    res = mod.render_gantt(tasks, timeline_width=20, style="unicode", title="Sprint")
    assert res["task_count"] == 3
    assert "◆" in res["text"]
    assert "Sprint" in res["text"]


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_box_flowchart", {"steps": []})["ok"] is False
    assert mod.handle_tool("render_table", {"headers": [], "rows": []})["ok"] is False
    assert mod.handle_tool("render_gantt", {"tasks": [{"name": "bad", "start": 5, "end": 2}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"steps": ["A", "B"], "direction": "horizontal"})
    assert mod.main(["--tool", "render_box_flowchart", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "─►" in out["result"]["text"]
