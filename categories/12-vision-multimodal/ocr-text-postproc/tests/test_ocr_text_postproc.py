"""Tests for ocr-text-postproc."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import ocr_text_postproc as mod


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID == "superai-ocr-text-postproc"
    assert data["category"] == "视觉与多模态"
    assert data["execution_mode"] == "hybrid"


def test_clean_hyphen_and_cjk_spacing() -> None:
    raw = "中文English测试2O26年\ninter-\nnational   standard"
    res = mod.handle_tool("clean_ocr_text", {"text": raw})
    assert res["ok"] is True
    txt = res["result"]["text"]
    assert "中文 English 测试 2026 年" in txt
    assert "international standard" in txt
    assert res["result"]["changes"]["hyphen_joins"] == 1


def test_clean_glyph_confusion_toggle() -> None:
    raw = "rnore value 1O0 and l23"
    fixed = mod.clean_ocr_text(raw, fix_glyphs=True)["text"]
    unfixed = mod.clean_ocr_text(raw, fix_glyphs=False)["text"]
    assert "more" in fixed and "100" in fixed and "123" in fixed
    assert "rnore" in unfixed and "1O0" in unfixed


def test_sort_reading_order_single_column() -> None:
    blocks = [
        {"text": "World", "bbox": [120, 12, 50, 20]},
        {"text": "Footer", "bbox": [10, 100, 80, 20]},
        {"text": "Hello", "bbox": [10, 10, 50, 20]},
    ]
    res = mod.handle_tool("sort_reading_order", {"blocks": blocks, "row_tolerance": 10})
    assert res["ok"] is True
    assert res["result"]["joined_text"] == "Hello World\nFooter".replace(" ", "\n")


def test_sort_reading_order_two_columns() -> None:
    blocks = [
        {"text": "R1", "bbox": [220, 10, 80, 20]},
        {"text": "L2", "bbox": [10, 50, 80, 20]},
        {"text": "R2", "bbox": [220, 50, 80, 20]},
        {"text": "L1", "bbox": [10, 10, 80, 20]},
    ]
    res = mod.handle_tool("sort_reading_order", {"blocks": blocks, "columns": 2})
    assert res["ok"] is True
    assert [b["text"] for b in res["result"]["ordered_blocks"]] == ["L1", "L2", "R1", "R2"]


def test_extract_kv_and_tables() -> None:
    text = (
        "Invoice No: INV-2026-01\n"
        "客户：SuperAI\n\n"
        "| Item | Qty | Price |\n"
        "| --- | --- | --- |\n"
        "| Widget | 2 | 10 |\n"
        "| Cable | 3 | 5 |\n"
    )
    res = mod.handle_tool("extract_kv_and_tables", {"text": text})
    assert res["ok"] is True
    assert res["result"]["kv_pairs"] == {"Invoice No": "INV-2026-01", "客户": "SuperAI"}
    assert res["result"]["table_count"] == 1
    assert res["result"]["tables"][0]["records"][0] == {"Item": "Widget", "Qty": "2", "Price": "10"}


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("sort_reading_order", {"blocks": [], "columns": 5})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3
    assert mod.main(["--tool", "extract_kv_and_tables", "--args", '{"text": "A: 1"}']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["kv_pairs"] == {"A": "1"}
