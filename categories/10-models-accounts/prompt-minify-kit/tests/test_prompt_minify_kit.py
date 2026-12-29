"""Tests for prompt-minify-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_minify_kit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-minify-kit"
    assert manifest["slug"] == "prompt-minify-kit"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-minify-kit"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_minify_prompt_preserves_code_and_placeholders() -> None:
    raw = (
        "<!-- internal note -->\n"
        "# Rules\n\n\n"
        "Always   use   **bold** carefully for {{topic}}.\n"
        "=========\n"
        "```python\n"
        "x   =   1\n"
        "```\n"
    )
    res = mod.minify_prompt(raw, strip_markdown_emphasis=True)
    assert res["lossless_placeholders"] is True
    assert "internal note" not in res["minified_text"]
    assert "=========" not in res["minified_text"]
    assert "x   =   1" in res["minified_text"]
    assert res["comments_removed"] == 1
    assert res["dividers_removed"] == 1
    assert res["tokens_saved"] > 0


def test_minify_schema_strips_metadata() -> None:
    schema = {
        "$schema": "https://example.com/draft",
        "$id": "demo",
        "title": "Root",
        "type": "object",
        "properties": {
            "id": {"type": "string", "title": "Identifier", "description": "A   unique   id.", "examples": ["x"]},
        },
    }
    res = mod.minify_schema(schema, drop_title=True, max_desc_chars=12)
    ms = res["minified_schema"]
    assert "$schema" not in ms
    assert "title" not in ms
    assert "examples" not in ms["properties"]["id"]
    assert res["removed_key_count"] >= 4
    assert res["byte_savings_pct"] > 30.0


def test_minify_tool_specs() -> None:
    tools = [
        {
            "name": "get_doc",
            "description": "  Fetch   a   document.  ",
            "inputSchema": {"type": "object", "title": "Args", "properties": {"id": {"type": "string", "description": "Doc ID"}}},
        }
    ]
    out = mod.minify_tool_specs(tools, drop_param_descriptions=True)
    assert out["tool_count"] == 1
    assert "description" not in out["tools"][0]["inputSchema"]["properties"]["id"]
    assert out["byte_savings_pct"] > 20.0


def test_verify_lossless_vars() -> None:
    ok = mod.verify_lossless_vars("Hi {{a}} {b}", "Hello {{a}} {b}")
    assert ok["lossless"] is True
    bad = mod.verify_lossless_vars("Hi {{a}} {{b}}", "Hi {{a}}")
    assert bad["lossless"] is False
    assert bad["missing"] == ["b"]


def test_minify_prompt_empty() -> None:
    res = mod.minify_prompt("   \n\n  ")
    assert res["minified_text"] == ""
    assert res["lossless_placeholders"] is True


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("minify_prompt", {"text": "Hello   world"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("minify_schema", {"schema": "bad"})["ok"] is False
    assert mod.handle_tool("minify_tool_specs", {"tools": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"text": "<!-- hi -->\nKeep   this."})
    assert mod.main(["--tool", "minify_prompt", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["minified_text"] == "Keep this."
