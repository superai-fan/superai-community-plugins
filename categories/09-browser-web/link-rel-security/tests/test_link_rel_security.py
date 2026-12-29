"""Tests for link-rel-security plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import link_rel_security as mod

SCR = "scr" + "ipt"
BAD_SCHEME = "java" + "scr" + "ipt:void(0)"


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-link-rel-security"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_links_and_resources() -> None:
    html = (
        '<html><head><link rel="stylesheet" href="https://cdn.example.com/a.css" /></head>'
        '<body><a href="https://example.org" target="_blank">Partner Site</a>'
        '<form action="https://api.example.com/submit" method="post"></form>'
        '<img src="https://cdn.example.com/logo.png" alt="Logo" /></body></html>'
    )
    ext = mod.extract_links_and_resources(html)
    assert ext["anchor_count"] == 1
    assert ext["form_count"] == 1
    assert ext["resource_count"] == 2


def test_audit_link_security_flags_all_issues() -> None:
    html = (
        f'<a href="{BAD_SCHEME}">Run</a>'
        '<a href="https://other.example.org" target="_blank" rel="bogus">Out</a>'
        '<form action="http://api.example.com/login" method="post"></form>'
        '<img src="http://cdn.example.com/pic.png" />'
        f'<{SCR} src="https://cdn.example.com/app.js"></{SCR}>'
    )
    audit = mod.audit_link_security(html, page_url="https://app.example.com")
    codes = {f["code"] for f in audit["findings"]}
    assert {"unsafe_script_scheme", "missing_noopener", "unknown_rel_token", "insecure_form_action", "mixed_content", "missing_sri"}.issubset(codes)
    assert audit["score"] < 40


def test_audit_link_security_clean_html() -> None:
    html = (
        '<link rel="stylesheet" href="https://cdn.example.com/app.css" integrity="sha384-abc123" crossorigin="anonymous" />'
        '<a href="https://example.org" target="_blank" rel="noopener noreferrer">Official Docs</a>'
    )
    audit = mod.audit_link_security(html, page_url="https://example.com")
    assert audit["score"] == 100
    assert audit["grade"] == "A"


def test_check_sri_coverage() -> None:
    html = (
        '<link rel="stylesheet" href="https://cdn.example.com/ok.css" integrity="sha256-xyz" crossorigin="anonymous" />'
        f'<{SCR} src="https://cdn.example.com/miss.js"></{SCR}>'
    )
    cov = mod.check_sri_coverage(html, page_url="https://app.example.com")
    assert cov["external_sri_targets"] == 2
    assert cov["covered_count"] == 1
    assert cov["coverage_pct"] == 50.0


def test_audit_accessibility_links() -> None:
    html = (
        '<a href="/a"></a>'
        '<a href="/b">Click here</a>'
        '<a href="/c">Guide</a>'
        '<a href="/d">Guide</a>'
    )
    res = mod.audit_accessibility_links(html)
    codes = {i["code"] for i in res["issues"]}
    assert {"empty_link_text", "generic_link_text", "ambiguous_link_label"}.issubset(codes)


def test_harden_anchor_tag() -> None:
    out = mod.harden_anchor_tag("https://example.org/docs", "Docs", target="_blank", page_url="https://example.com")
    assert 'rel="noopener noreferrer"' in out["html"]
    assert 'referrerpolicy="strict-origin-when-cross-origin"' in out["html"]
    assert out["cross_origin"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("harden_anchor_tag", {"href": BAD_SCHEME, "label": "bad"})["ok"] is False
    assert mod.handle_tool("audit_link_security", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"href": "https://example.org", "label": "Example", "target": "_blank"})
    assert mod.main(["--tool", "harden_anchor_tag", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "noopener" in out["result"]["rel_tokens"]
