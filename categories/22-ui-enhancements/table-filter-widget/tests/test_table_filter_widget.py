"""Tests for table-filter-widget."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR / "src"))

import table_filter_widget as mod  # noqa: E402

ROWS = [
    {"name": "Alpha", "region": "APAC", "score": 92, "active": True},
    {"name": "Beta", "region": "EMEA", "score": 55, "active": False},
    {"name": "Gamma", "region": "APAC", "score": 78, "active": True},
    {"name": "Delta <1>", "region": "NA", "score": 100, "active": True},
    {"name": "Epsilon", "region": "EMEA", "score": 40, "active": False},
]


def test_build_table_spec_infers_types_and_pagination() -> None:
    res = mod.handle_tool("build_table_spec", {
        "rows": ROWS,
        "page": 1,
        "page_size": 2,
        "sort_by": "score",
        "sort_dir": "desc",
    })
    assert res["ok"] is True
    out = res["result"]
    types = {c["name"]: c["type"] for c in out["columns"]}
    assert types == {"name": "string", "region": "string", "score": "number", "active": "boolean"}
    assert out["pagination"]["total_pages"] == 3
    assert out["pagination"]["has_next"] is True
    assert out["rows"][0]["name"] == "Delta <1>"


def test_filters_range_and_substring() -> None:
    res = mod.handle_tool("build_table_spec", {
        "rows": ROWS,
        "filters": {"region": "apac", "score": {"min": 80}},
    })
    assert res["ok"] is True
    assert len(res["result"]["rows"]) == 1
    assert res["result"]["rows"][0]["name"] == "Alpha"


def test_render_html_table_escaped_with_svg_sparklines() -> None:
    res = mod.handle_tool("render_html_table", {
        "rows": ROWS,
        "title": "Metrics & Scores",
        "theme": "light",
        "sparklines": True,
    })
    assert res["ok"] is True
    doc = res["result"]["html"]
    assert "Delta &lt;1&gt;" in doc
    assert "Metrics &amp; Scores" in doc
    assert "<svg" in doc
    assert "https://" not in doc


def test_render_markdown_table_with_bar_glyphs() -> None:
    res = mod.handle_tool("render_markdown_table", {
        "rows": ROWS[:2],
        "columns": ["name", "score"],
        "bar_glyphs": True,
    })
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "| name | score |" in md
    assert "█" in md
    assert "Page 1/1" in md


def test_empty_rows_handled_gracefully() -> None:
    res = mod.handle_tool("render_html_table", {"rows": [], "columns": ["a", "b"]})
    assert res["ok"] is True
    assert "No matching rows" in res["result"]["html"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_table_spec", {"rows": "not-a-list"})["ok"] is False
    assert mod.handle_tool("build_table_spec", {"rows": ROWS, "sort_dir": "sideways"})["ok"] is False
    assert mod.handle_tool("build_table_spec", {"rows": ROWS, "page": 0})["ok"] is False
    assert mod.handle_tool("render_html_table", {"rows": ROWS, "theme": "neon"})["ok"] is False


def test_cli_main_and_manifest(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-table-filter-widget"
    assert mod.main(["--tool", "render_markdown_table", "--args", json.dumps({"rows": ROWS[:1]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True

    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "table-filter-widget"
    assert manifest["category"] == "UI 增强"
