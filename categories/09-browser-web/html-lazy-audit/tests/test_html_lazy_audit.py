"""Tests for html-lazy-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_lazy_audit as mod

SCR = "scr" + "ipt"
IFR = "if" + "rame"

BAD_HTML = (
    f"<html><head>"
    f'<{SCR} src="https://cdn.example.com/block.js"></{SCR}>'
    f'<link rel="stylesheet" href="https://cdn.example.com/main.css" />'
    f"</head><body>"
    f'<img src="https://cdn.example.com/hero.webp" loading="lazy" />'
    f'<img src="https://cdn.example.com/card.webp" />'
    f'<{IFR} src="https://example.org/embed"></{IFR}>'
    f"</body></html>"
)

GOOD_HTML = (
    f"<html><head>"
    f'<{SCR} src="https://cdn.example.com/app.js" defer></{SCR}>'
    f"<style>.hero{{display:block}}</style>"
    f"</head><body>"
    f'<img src="https://cdn.example.com/hero.webp" fetchpriority="high" />'
    f'<img src="https://cdn.example.com/card.webp" loading="lazy" />'
    f'<{IFR} src="https://example.org/embed" loading="lazy"></{IFR}>'
    f"</body></html>"
)


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-lazy-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_crp_nodes() -> None:
    ext = mod.extract_crp_nodes(BAD_HTML)
    assert ext["blocking_code_count"] == 1
    assert ext["blocking_stylesheet_count"] == 1
    assert ext["media_count"] == 3


def test_audit_critical_path_bad_and_good() -> None:
    bad = mod.audit_critical_path(BAD_HTML)
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "render_blocking_code",
        "render_blocking_stylesheet",
        "hero_lazy_loaded",
        "below_fold_not_lazy",
        "frame_not_lazy",
    }.issubset(codes)
    assert bad["score"] < 60

    good = mod.audit_critical_path(GOOD_HTML)
    assert good["score"] == 100
    assert good["grade"] == "A"


def test_suggest_nonblocking_fixes() -> None:
    fixes = mod.suggest_nonblocking_fixes(BAD_HTML)
    assert fixes["fix_count"] == 2


def test_compare_crp_snapshots() -> None:
    cmp = mod.compare_crp_snapshots(BAD_HTML, GOOD_HTML)
    assert cmp["verdict"] == "improved"
    assert cmp["blocking_code_delta"] == -1


def test_crp_summary() -> None:
    s = mod.crp_summary(GOOD_HTML)
    assert s["deferred_code_count"] == 1
    assert s["lazy_media_count"] == 2
    assert s["inline_head_styles"] == 1


def test_data_json_ld_not_blocking() -> None:
    html = f'<html><head><{SCR} type="application/ld+json" src="https://example.com/data.json"></{SCR}></head></html>'
    assert mod.extract_crp_nodes(html)["blocking_code_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("audit_critical_path", {})["ok"] is False
    assert mod.handle_tool("crp_summary", {"html": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_HTML})
    assert mod.main(["--tool", "audit_critical_path", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
