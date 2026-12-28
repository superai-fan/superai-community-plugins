"""Tests for split-diff-viewer."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_DIR / "src"))

import split_diff_viewer as mod  # noqa: E402

OLD_SAMPLE = "\n".join([f"line {i}" for i in range(1, 12)]) + "\n"
NEW_SAMPLE = "\n".join([f"line {i}" if i != 6 else "line SIX" for i in range(1, 12)]) + "\nline 12\n"


def test_compute_split_diff_with_intraline_and_folding() -> None:
    res = mod.handle_tool("compute_split_diff", {
        "old_text": OLD_SAMPLE,
        "new_text": NEW_SAMPLE,
        "context_lines": 1,
        "fold_context": True,
    })
    assert res["ok"] is True
    out = res["result"]
    kinds = [r["kind"] for r in out["rows"]]
    assert "fold" in kinds
    assert "replace" in kinds
    assert "insert" in kinds
    rep = next(r for r in out["rows"] if r["kind"] == "replace")
    assert rep["left_spans"] and rep["right_spans"]
    assert out["stats"]["folded"] > 0


def test_compute_split_diff_identical_folds_all() -> None:
    text = "alpha\nbeta\ngamma\n"
    res = mod.handle_tool("compute_split_diff", {"old_text": text, "new_text": text})
    assert res["ok"] is True
    assert res["result"]["stats"]["similarity"] == 1.0
    assert res["result"]["rows"][0]["kind"] == "fold"
    assert res["result"]["rows"][0]["folded_count"] == 3


def test_render_split_html_escaped_and_themes() -> None:
    res = mod.handle_tool("render_split_html", {
        "old_text": "val = <b>1</b>\n",
        "new_text": "val = <b>2</b>\n",
        "left_label": "v1 <old>",
        "right_label": "v2 & new",
        "theme": "light",
    })
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert "v1 &lt;old&gt;" in html_out
    assert "v2 &amp; new" in html_out
    assert '<mark class="hl-del">' in html_out
    assert '<mark class="hl-add">' in html_out
    assert "https://" not in html_out


def test_diff_stats_delete_and_insert() -> None:
    res = mod.handle_tool("diff_stats", {
        "old_text": "a\nb\nc\n",
        "new_text": "a\nd\n",
    })
    assert res["ok"] is True
    st = res["result"]
    assert st["modified"] == 1
    assert st["deleted"] == 1
    assert st["unchanged"] == 1
    assert st["hunks"] == 1


def test_error_handling() -> None:
    assert mod.handle_tool("missing", {})["ok"] is False
    assert mod.handle_tool("compute_split_diff", {"old_text": 1, "new_text": "a"})["ok"] is False
    assert mod.handle_tool("compute_split_diff", {"old_text": "a", "new_text": "b", "context_lines": 99})["ok"] is False
    assert mod.handle_tool("render_split_html", {"old_text": "a", "new_text": "b", "theme": "retro"})["ok"] is False


def test_cli_main_and_manifest(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-split-diff-viewer"
    assert mod.main(["--tool", "diff_stats", "--args", '{"old_text":"x","new_text":"y"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["modified"] == 1

    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "split-diff-viewer"
    assert manifest["category"] == "UI 增强"
