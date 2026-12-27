"""Tests for chat-export-studio plugin."""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chat_export_studio as mod  # noqa: E402


def _sample_messages() -> list[dict]:
    dangerous = "<" + "script" + ">alert(1)</" + "script" + ">"
    return [
        {"role": "system", "timestamp": "2026-12-01T08:00:00Z", "content": "Be safe."},
        {"role": "user", "name": "Alice", "timestamp": "2026-12-01T08:01:00Z", "content": f"Test {dangerous} & \"quotes\""},
        {"role": "assistant", "timestamp": "2026-12-01T08:02:00Z", "content": "=1+1 formula check\nSecond line 中文"},
    ]


def test_export_markdown() -> None:
    res = mod.handle_tool(
        "export_markdown",
        {"title": "Audit Sync", "messages": _sample_messages(), "tags": ["qa", "export"]},
    )
    assert res["ok"] is True
    md = res["result"]["content"]
    assert md.startswith("# Audit Sync")
    assert "**Tags:** qa, export" in md
    assert "### User (Alice)" in md
    assert "assistant: 1" in md


def test_export_html_escaped_and_self_contained() -> None:
    res = mod.handle_tool(
        "export_html",
        {"title": "Safe <Title>", "messages": _sample_messages(), "tags": ["<tag>"], "lang": "zh-CN"},
    )
    assert res["ok"] is True
    doc = res["result"]["content"]
    assert res["result"]["self_contained"] is True
    assert "<style>" in doc
    assert "&lt;Title&gt;" in doc
    assert "&lt;" + "script" + "&gt;" in doc
    low = doc.lower()
    assert ("<" + "script") not in low
    assert ("<" + "link") not in low
    assert ("<" + "iframe") not in low


def test_export_csv_with_formula_sanitization() -> None:
    res = mod.handle_tool("export_csv", {"messages": _sample_messages(), "sanitize_formulas": True})
    assert res["ok"] is True
    rows = list(csv.DictReader(io.StringIO(res["result"]["content"])))
    assert len(rows) == 3
    assert rows[2]["content"].startswith("'=1+1")
    assert rows[1]["name"] == "Alice"
    assert int(rows[2]["char_count"]) > 10


def test_export_csv_unsanitized_and_no_header() -> None:
    res = mod.handle_tool(
        "export_csv",
        {"messages": [{"role": "user", "content": "=SUM(A1)"}], "include_header": False, "sanitize_formulas": False},
    )
    assert res["ok"] is True
    rows = list(csv.reader(io.StringIO(res["result"]["content"])))
    assert len(rows) == 1
    assert rows[0][5] == "=SUM(A1)"


def test_invalid_inputs_and_unknown_tool() -> None:
    assert mod.handle_tool("export_html", {"messages": "invalid"})["ok"] is False
    assert mod.handle_tool("export_markdown", {"messages": [{"content": "missing role"}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main() -> None:
    assert mod.main(["--list-tools"]) == 0
    assert mod.main(["--tool", "export_markdown", "--args", json.dumps({"messages": _sample_messages()})]) == 0
    assert mod.main(["--tool", "export_csv", "--args", "not-json"]) == 2


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == "superai-chat-export-studio"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
