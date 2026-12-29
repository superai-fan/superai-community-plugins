"""Unit tests for theme-token-audit plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import theme_token_audit as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-theme-token-audit"
    assert manifest["slug"] == "theme-token-audit"
    assert manifest["category"] == "主题与外观"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_audit_contrast_pairs_with_json_and_css() -> None:
    res = mod.handle_tool(
        "audit_contrast_pairs",
        {
            "tokens": {"text": {"primary": {"$value": "#111111"}, "weak": "#AAAAAA"}},
            "css": ":root { --bg: #FFFFFF; }",
            "pairs": [
                {"fg": "text-primary", "bg": "--bg", "label": "Primary"},
                {"fg": "text-weak", "bg": "--bg", "label": "Weak"},
            ],
            "level": "AA",
        },
    )
    assert res["ok"] is True
    payload = res["result"]
    assert payload["failing_count"] == 1
    assert payload["all_pass"] is False
    weak_row = payload["results"][1]
    assert weak_row["passes"] is False
    assert weak_row["suggested_ratio"] >= 4.5


def test_suggest_accessible_fix_darken_and_lighten() -> None:
    dark_fix = mod.suggest_accessible_fix("#94A3B8", "#FFFFFF", level="AA")
    assert dark_fix["already_passing"] is False
    assert dark_fix["direction"] == "darken"
    assert dark_fix["suggested_ratio"] >= 4.5

    light_fix = mod.suggest_accessible_fix("#334155", "#0B0F19", level="AAA")
    assert light_fix["already_passing"] is False
    assert light_fix["direction"] == "lighten"
    assert light_fix["suggested_ratio"] >= 7.0


def test_audit_token_hygiene_detects_all_issues() -> None:
    css = """
    :root {
      --primary: #2563EB;
      --link: #2563eb;
      --unused: #10B981;
      --broken: #ZZZZZZ;
    }
    .btn { color: var(--primary); background: #FF5500; }
    """
    res = mod.handle_tool("audit_token_hygiene", {"css": css})
    assert res["ok"] is True
    payload = res["result"]
    assert "#2563EB" in payload["duplicate_colors"]
    assert "--unused" in payload["unused_tokens"]
    assert "--primary" not in payload["unused_tokens"]
    assert "#FF5500" in payload["hardcoded_css_colors"]
    assert len(payload["invalid_tokens"]) == 1
    assert payload["hygiene_score"] < 100


def test_already_passing_fix_returns_unchanged() -> None:
    res = mod.suggest_accessible_fix("#000000", "#FFFFFF", level="AAA")
    assert res["already_passing"] is True
    assert res["suggested_fg"] == "#000000"
    assert res["direction"] == "none"


def test_error_handling() -> None:
    assert mod.handle_tool("missing", {})["ok"] is False
    assert mod.handle_tool("suggest_accessible_fix", {"fg": "bad", "bg": "#FFFFFF"})["ok"] is False
    assert mod.handle_tool("suggest_accessible_fix", {"fg": "#111111", "bg": "#FFFFFF", "level": "ZZZ"})["ok"] is False
    assert mod.handle_tool("audit_contrast_pairs", {"pairs": []})["ok"] is False
    assert mod.handle_tool("audit_token_hygiene", {})["ok"] is False


def test_main_cli(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "suggest_accessible_fix", "--args", '{"fg":"#999999","bg":"#FFFFFF"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["suggested_ratio"] >= 4.5

    assert mod.main(["--tool", "suggest_accessible_fix", "--args", "bad-json"]) == 1
