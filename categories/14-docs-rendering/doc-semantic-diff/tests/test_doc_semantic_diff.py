"""Unit tests for doc-semantic-diff plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import doc_semantic_diff as mod  # noqa: E402


def test_diff_documents_paragraph_and_unified() -> None:
    before = "First paragraph.\n\nSecond paragraph old.\n\nThird paragraph."
    after = "First paragraph.\n\nSecond paragraph new.\n\nThird paragraph.\n\nFourth paragraph."
    res = mod.handle_tool("diff_documents", {"before": before, "after": after, "granularity": "paragraph"})
    assert res["ok"] is True
    data = res["result"]
    assert data["stats"]["added"] == 1
    assert data["stats"]["modified"] == 1
    assert data["stats"]["unchanged"] == 2
    assert 0.0 < data["similarity"] < 1.0
    assert "--- before" in data["unified_diff"]
    assert "+++ after" in data["unified_diff"]


def test_diff_documents_sentence_and_ignore_case() -> None:
    before = "Hello world. Foo bar!"
    after = "hello world. Baz qux?"
    res = mod.handle_tool(
        "diff_documents",
        {"before": before, "after": after, "granularity": "sentence", "ignore_case": True},
    )
    assert res["ok"] is True
    assert res["result"]["stats"]["unchanged"] == 1
    assert res["result"]["stats"]["modified"] == 1


def test_detect_moved_sections_reordered_and_renamed() -> None:
    before = "# Intro\nWelcome.\n\n# Security\nKeep secrets safe and validate all inputs carefully.\n\n# Usage\nRun the CLI tool."
    after = "# Intro\nWelcome.\n\n# Usage\nRun the CLI tool.\n\n# Safety\nKeep secrets safe and validate all inputs carefully."
    res = mod.handle_tool("detect_moved_sections", {"before": before, "after": after, "threshold": 0.75})
    assert res["ok"] is True
    data = res["result"]
    assert data["moved_count"] >= 2
    by_old = {m["before_heading"]: m for m in data["moved_sections"]}
    assert by_old["Security"]["after_heading"] == "Safety"
    assert by_old["Security"]["renamed"] is True
    assert by_old["Security"]["reordered"] is True
    assert by_old["Usage"]["reordered"] is True


def test_render_diff_html_escaped_self_contained() -> None:
    res = mod.handle_tool(
        "render_diff_html",
        {"before": "<b>old</b>", "after": "<script>alert(1)</script>", "title": "Check <Diff>"},
    )
    assert res["ok"] is True
    html_out = res["result"]["html"]
    assert res["result"]["self_contained"] is True
    assert "<script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "&lt;b&gt;old&lt;/b&gt;" in html_out
    assert "<title>Check &lt;Diff&gt;</title>" in html_out
    assert "<link" not in html_out.lower()
    assert "<iframe" not in html_out.lower()


def test_error_handling() -> None:
    assert mod.handle_tool("nope", {})["ok"] is False
    assert mod.handle_tool("diff_documents", {"before": 1, "after": "x"})["ok"] is False
    assert mod.handle_tool("diff_documents", {"before": "a", "after": "b", "granularity": "word"})["ok"] is False
    assert mod.handle_tool("detect_moved_sections", {"before": "a", "after": "b", "threshold": 0.1})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    code = mod.main(
        ["--tool", "diff_documents", "--args", json.dumps({"before": "a", "after": "a", "granularity": "line"})]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["similarity"] == 1.0


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "doc-semantic-diff"
    assert manifest["category"] == "文档与渲染"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
