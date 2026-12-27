"""Tests for css-var-token-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_var_token_lab as mod

THEME_CSS = """
:root {
  --bg: #ffffff;
  --fg: #111111;
  --brand: #2563eb;
  --surface: var(--bg);
}
.dark {
  --bg: #0f172a;
  --fg: #f8fafc;
}
body {
  background: var(--surface);
  color: var(--fg);
  border-color: var(--missing-border);
}
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-var-token-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_css_tokens() -> None:
    ext = mod.extract_css_tokens(THEME_CSS)
    assert ext["scope_count"] == 2
    assert ext["defined_token_count"] == 4
    assert ext["usage_count"] == 4


def test_audit_token_graph_undefined_and_unused() -> None:
    audit = mod.audit_token_graph(THEME_CSS)
    assert "--missing-border" in audit["undefined_tokens"]
    assert "--brand" in audit["unused_tokens"]
    assert "--missing-border" in audit["missing_fallback_tokens"]


def test_audit_token_graph_detects_cycles() -> None:
    cyc_css = ":root { --a: var(--b); --b: var(--c); --c: var(--a); }"
    audit = mod.audit_token_graph(cyc_css)
    assert len(audit["cycles"]) == 1
    assert audit["score"] < 80


def test_check_theme_parity() -> None:
    parity = mod.check_theme_parity(THEME_CSS, ":root", ".dark")
    assert parity["shared_count"] == 2
    assert set(parity["missing_in_dark"]) == {"--brand", "--surface"}
    assert parity["parity_pct"] == 50.0


def test_resolve_token_value_chain_and_cycle() -> None:
    res = mod.resolve_token_value(THEME_CSS, "--surface", scope=".dark")
    assert res["resolved"] == "#0f172a"
    assert res["chain"] == ["--surface", "--bg"]

    cyc = mod.resolve_token_value(":root { --x: var(--y); --y: var(--x); }", "--x")
    assert cyc["cycle"] is True


def test_export_tokens_json() -> None:
    exp = mod.export_tokens_json(THEME_CSS, scope=":root")
    assert exp["token_count"] == 4
    assert exp["tokens"]["--brand"] == "#2563eb"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("resolve_token_value", {"css": THEME_CSS, "token": "bg"})["ok"] is False
    assert mod.handle_tool("extract_css_tokens", {"css": ":root { --a: 1;"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"css": THEME_CSS, "scope": ".dark"})
    assert mod.main(["--tool", "export_tokens_json", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["token_count"] == 2
