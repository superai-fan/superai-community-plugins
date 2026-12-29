"""Tests for regex-visual-debug plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import regex_visual_debug as mod


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(data) == 14
    assert data["id"] == mod.PLUGIN_ID == "superai-regex-visual-debug"
    assert data["category"] == "工具与能力"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True


def test_inspect_named_and_indexed_groups() -> None:
    res = mod.handle_tool(
        "inspect_regex",
        {
            "pattern": r"(?P<user>[a-z]+)@(?P<domain>[a-z.]+)",
            "text": "contact alice@example.com or bob@example.org",
            "highlight_mode": "brackets",
        },
    )
    assert res["ok"] is True
    result = res["result"]
    assert result["match_count"] == 2
    assert result["highlighted"] == "contact «alice@example.com» or «bob@example.org»"
    first = result["matches"][0]
    assert first["named_groups"] == {"user": "alice", "domain": "example.com"}
    assert len(first["groups"]) == 2
    assert first["groups"][0]["name"] == "user"
    assert first["groups"][0]["index"] == 1


def test_highlight_modes_html_escapes() -> None:
    res = mod.handle_tool(
        "inspect_regex",
        {"pattern": r"tag", "text": "<b>tag</b>", "highlight_mode": "html"},
    )
    assert res["ok"] is True
    assert res["result"]["highlighted"] == "&lt;b&gt;<mark>tag</mark>&lt;/b&gt;"

    res_md = mod.handle_tool(
        "inspect_regex",
        {"pattern": r"foo", "text": "foo bar", "highlight_mode": "markdown"},
    )
    assert res_md["result"]["highlighted"] == "**`foo`** bar"


def test_preview_replace_and_count() -> None:
    res = mod.handle_tool(
        "preview_replace",
        {
            "pattern": r"(\d{4})-(\d{2})-(\d{2})",
            "text": "dates: 2026-01-02 and 2026-03-04",
            "replacement": r"\2/\3/\1",
            "count": 1,
        },
    )
    assert res["ok"] is True
    out = res["result"]
    assert out["replacements_made"] == 1
    assert out["output"] == "dates: 01/02/2026 and 2026-03-04"
    assert out["diffs"][0]["before"] == "2026-01-02"
    assert out["diffs"][0]["after"] == "01/02/2026"


def test_analyze_redos_levels() -> None:
    nested = mod.handle_tool("analyze_redos", {"pattern": r"(a+)+$"})["result"]
    assert nested["risk_level"] in ("high", "critical")
    assert nested["safe_for_untrusted_input"] is False
    assert any(f["rule"] == "nested_quantifier" for f in nested["findings"])

    dup_alt = mod.handle_tool("analyze_redos", {"pattern": r"(foo|foo)+"})["result"]
    assert any(f["rule"] == "duplicate_alternation" for f in dup_alt["findings"])

    safe = mod.handle_tool("analyze_redos", {"pattern": r"^[a-z0-9_-]{3,16}$"})["result"]
    assert safe["risk_level"] == "low"
    assert safe["safe_for_untrusted_input"] is True


def test_error_handling() -> None:
    assert mod.handle_tool("inspect_regex", {"pattern": "[unclosed", "text": "abc"})["ok"] is False
    assert mod.handle_tool("inspect_regex", {"pattern": "a", "text": "a", "flags": "z"})["ok"] is False
    assert mod.handle_tool("preview_replace", {"pattern": "a", "text": "a"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    code = mod.main([
        "--tool", "analyze_redos",
        "--args", json.dumps({"pattern": "(a+)+$"}),
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["score"] >= 50
