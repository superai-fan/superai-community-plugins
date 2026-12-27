"""Tests for superai-css-tok-compiler."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

LIGHT_TOKENS = {
    "color": {
        "$type": "color",
        "bg": {"$value": "#ffffff"},
        "ink": {"$value": "#0f172a"},
        "muted": {"$value": "#94a3b8"},
        "brand": {"500": {"$value": "#2563eb"}},
        "action": {"$value": "{color.brand.500}"},
    },
    "space": {
        "sm": {"$value": "8px", "$type": "dimension"},
    },
}

DARK_TOKENS = {
    "color": {
        "$type": "color",
        "bg": {"$value": "#0f172a"},
        "ink": {"$value": "#f8fafc"},
        "brand": {"500": {"$value": "#3b82f6"}},
        "action": {"$value": "{color.brand.500}"},
        "accent": {"$value": "#22d3ee"},
    },
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-css-tok-compiler"
    assert manifest["slug"] == "css-tok-compiler"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_resolve_tokens_aliases() -> None:
    resp = handle_tool("resolve_tokens", {"tokens": LIGHT_TOKENS})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["error_count"] == 0
    assert res["tokens"]["color.action"]["value"] == "#2563eb"
    assert res["tokens"]["color.bg"]["type"] == "color"


def test_resolve_detects_circular_and_missing_aliases() -> None:
    bad = {
        "alpha": {"$value": "{beta}"},
        "beta": {"$value": "{alpha}"},
        "broken": {"$value": "{ghost}"},
    }
    resp = handle_tool("resolve_tokens", {"tokens": bad})
    assert resp["ok"] is True
    codes = {e["code"] for e in resp["result"]["errors"]}
    assert "circular_alias" in codes
    assert "missing_alias" in codes


def test_compile_tokens_css_scss_js() -> None:
    css = handle_tool("compile_tokens", {"tokens": LIGHT_TOKENS, "format": "css", "prefix": "ds"})
    assert css["ok"] is True
    assert "--ds-color-action: #2563eb;" in css["result"]["output"]

    scss = handle_tool("compile_tokens", {"tokens": LIGHT_TOKENS, "format": "scss"})
    assert scss["ok"] is True
    assert "$color-action: #2563eb;" in scss["result"]["output"]

    js = handle_tool("compile_tokens", {"tokens": LIGHT_TOKENS, "format": "js"})
    assert js["ok"] is True
    assert 'export const COLOR_ACTION = "#2563eb";' in js["result"]["output"]


def test_diff_token_themes() -> None:
    resp = handle_tool("diff_token_themes", {"base_tokens": LIGHT_TOKENS, "target_tokens": DARK_TOKENS})
    assert resp["ok"] is True
    res = resp["result"]
    assert "color.accent" in res["added"]
    assert "space.sm" in res["removed"]
    changed_paths = {c["path"] for c in res["changed"]}
    assert {"color.bg", "color.ink", "color.action"}.issubset(changed_paths)


def test_audit_token_contrast() -> None:
    resp = handle_tool(
        "audit_token_contrast",
        {
            "tokens": LIGHT_TOKENS,
            "pairs": [
                {"fg": "color.ink", "bg": "color.bg"},
                {"fg": "color.muted", "bg": "color.bg"},
            ],
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["aa_pass_count"] == 1
    assert resp["result"]["results"][0]["aaa_normal"] is True


def test_token_compiler_summary() -> None:
    resp = handle_tool(
        "token_compiler_summary",
        {"tokens": LIGHT_TOKENS, "pairs": [{"fg": "color.ink", "bg": "color.bg"}]},
    )
    assert resp["ok"] is True
    assert resp["result"]["error_count"] == 0
    assert resp["result"]["contrast"]["aa_pass_count"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("compile_tokens", {"tokens": LIGHT_TOKENS, "format": "xml"})["ok"] is False
    assert handle_tool("resolve_tokens", {"tokens": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "compile_tokens", "--args", json.dumps({"tokens": LIGHT_TOKENS, "format": "css"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "compile_tokens", "--args", "{bad"]) == 1
