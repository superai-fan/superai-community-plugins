"""Tests for web-manifest-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import web_manifest_audit as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-web-manifest-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_and_audit_installable_manifest() -> None:
    gen = mod.generate_web_manifest(name="SuperAI Notes", short_name="Notes", description="Offline note app.")
    assert gen["audit"]["installable"] is True
    assert gen["audit"]["score"] == 100
    assert gen["audit"]["grade"] == "A"

    parsed = mod.parse_web_manifest(gen["manifest_json"])
    assert parsed["icon_count"] == 2
    assert parsed["display"] == "standalone"


def test_audit_pwa_installability_flags_blockers() -> None:
    broken = {
        "start_url": "/other/home",
        "scope": "/app/",
        "display": "browser",
        "theme_color": "not-a-color",
        "icons": [{"src": "/tiny.png", "sizes": "48x48"}],
        "shortcuts": [{"name": "Broken"}],
    }
    audit = mod.audit_pwa_installability(broken)
    codes = {e["code"] for e in audit["errors"]}
    assert audit["installable"] is False
    assert {
        "missing_name",
        "start_url_outside_scope",
        "display_not_installable",
        "invalid_theme_color",
        "missing_icon_192",
        "missing_icon_512",
        "invalid_shortcut",
    }.issubset(codes)


def test_validate_icon_set_checks_square_and_duplicates() -> None:
    res = mod.validate_icon_set([
        {"src": "/a.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/a.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/wide.png", "sizes": "600x400", "type": "image/png", "purpose": "maskable"},
    ])
    wcodes = {w["code"] for w in res["warnings"]}
    assert res["has_192"] is True
    assert res["has_512"] is False
    assert res["has_maskable"] is True
    assert {"duplicate_icon", "non_square_icon"}.issubset(wcodes)


def test_validate_icon_set_svg_any() -> None:
    res = mod.validate_icon_set([{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}])
    assert res["has_192"] is True
    assert res["has_512"] is True
    assert res["errors"] == []


def test_diff_web_manifests_detects_breaking_changes() -> None:
    base = mod.generate_web_manifest(name="App", start_url="/app/", scope="/app/")["manifest"]
    cand = dict(base, id="/v2/", scope="/v2/", start_url="/v2/")
    diff = mod.diff_web_manifests(base, cand)
    assert diff["has_breaking_changes"] is True
    assert len(diff["breaking_changes"]) == 3


def test_parse_web_manifest_accepts_json_string() -> None:
    p = mod.parse_web_manifest('{"name": "String App", "display": "standalone"}')
    assert p["name"] == "String App"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_web_manifest", {"manifest": "{bad"})["ok"] is False
    assert mod.handle_tool("generate_web_manifest", {"name": ""})["ok"] is False
    assert mod.handle_tool("validate_icon_set", {"icons": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"name": "CLI App"})
    assert mod.main(["--tool", "generate_web_manifest", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["audit"]["installable"] is True
