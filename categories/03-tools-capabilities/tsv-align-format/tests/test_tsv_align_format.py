"""Tests for tsv-align-format plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tsv_align_format as mod

ROWS = [
    {"项目": "查询引擎", "score": 98, "note": "fast and clean"},
    {"项目": "API", "score": 92, "note": "中文英文混合长文本测试"},
]


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tsv-align-format"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_format_table_styles_and_cjk_alignment() -> None:
    md = mod.format_table(data=ROWS, style="markdown", sort_by="score", descending=False)
    lines = md["formatted"].splitlines()
    assert lines[2].startswith("| API")
    assert "---:" in lines[1]

    box = mod.format_table(data=ROWS, style="box")
    box_lines = box["formatted"].splitlines()
    widths = {mod._display_width(ln) for ln in box_lines}
    assert len(widths) == 1  # Every box row must have identical CJK display width!


def test_convert_table_cross_formats() -> None:
    tsv_out = mod.convert_table("tsv", data=ROWS, columns=["项目", "score"])
    assert "项目\tscore" in tsv_out["output"]

    json_back = mod.convert_table("json", text=tsv_out["output"], input_format="tsv")
    assert len(json.loads(json_back["output"])) == 2


def test_measure_display_widths() -> None:
    res = mod.measure_display_widths(data=ROWS)
    by_col = {c["column"]: c for c in res["columns"]}
    assert by_col["项目"]["contains_wide_chars"] is True
    assert by_col["项目"]["max_display_width"] == 8
    assert by_col["score"]["is_numeric"] is True


def test_transpose_table() -> None:
    res = mod.transpose_table(data=ROWS, style="markdown")
    assert res["row_count"] == 3
    assert "row_1" in res["formatted"]


def test_wrap_table_cells_uniform_width() -> None:
    res = mod.wrap_table_cells(data=ROWS, max_col_width=10)
    widths = {mod._display_width(ln) for ln in res["formatted"].splitlines()}
    assert len(widths) == 1
    assert res["line_count"] > 5


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("format_table", {})["ok"] is False
    assert mod.handle_tool("format_table", {"data": ROWS, "style": "html"})["ok"] is False
    assert mod.handle_tool("convert_table", {"data": ROWS, "output_format": "csv", "columns": ["nope"]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("measure_display_widths", {"data": ROWS})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "measure_display_widths"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"data": [{"k": "a", "v": 1}], "style": "compact"})
    assert mod.main(["--tool", "format_table", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "a" in out["result"]["formatted"]
