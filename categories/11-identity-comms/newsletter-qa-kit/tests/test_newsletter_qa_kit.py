"""Tests for newsletter-qa-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import newsletter_qa_kit as mod

GOOD_HTML = (
    "<html><body>"
    '<p style="color:#111">Weekly engineering release notes are now live with performance updates.</p>'
    '<img src="https://example.com/banner.png" alt="Release banner" width="600" height="200">'
    '<p><a href="https://example.com/notes">Read notes</a> | <a href="https://example.com/unsub">Unsubscribe</a></p>'
    "</body></html>"
)
GOOD_TEXT = "Weekly engineering release notes are now live with performance updates. Read notes. Unsubscribe."


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-newsletter-qa-kit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_audit_html_newsletter_pass() -> None:
    res = mod.audit_html_newsletter(
        GOOD_HTML,
        plain_text=GOOD_TEXT,
        subject="Weekly Release Notes",
        headers={"List-Unsubscribe": "<https://example.com/unsub>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    )
    assert res["verdict"] == "pass"
    assert res["score"] == 100


def test_audit_html_newsletter_flags_issues() -> None:
    bad_html = (
        '<div style="display:flex"><p>ACT NOW!!! Free money guaranteed!!!</p>'
        '<img src="https://example.com/a.png">'
        '<a href="' + 'http' + '://example.com/x">link</a>'
        '<' + 'script>x()</' + 'script></div>'
    )
    res = mod.audit_html_newsletter(bad_html, subject="URGENT FREE MONEY NOW!!!!")
    assert res["verdict"] == "fail"
    codes = {i["code"] for i in res["issues"]}
    assert {"SCRIPT_TAG_IN_EMAIL", "MISSING_UNSUBSCRIBE_LINK", "MISSING_IMAGE_ALT", "INSECURE_HTTP_LINKS", "ALL_CAPS_SUBJECT", "MISSING_PLAIN_TEXT"} <= codes


def test_check_unsubscribe_compliance_zh() -> None:
    res = mod.check_unsubscribe_compliance("<p>点击此处取消订阅</p>")
    assert res["has_visible_unsubscribe"] is True
    assert res["compliant"] is True


def test_scan_spam_triggers() -> None:
    res = mod.scan_spam_triggers("Act now for free money, guaranteed!", subject="LIMITED TIME OFFER")
    assert res["trigger_count"] >= 3
    assert res["risk_level"] == "high"


def test_inspect_images_and_links() -> None:
    res = mod.inspect_images_and_links(GOOD_HTML)
    assert res["image_count"] == 1
    assert res["missing_alt_count"] == 0
    assert res["link_count"] == 2


def test_check_plain_text_parity() -> None:
    ok = mod.check_plain_text_parity(GOOD_HTML, GOOD_TEXT)
    assert ok["parity_ok"] is True
    low = mod.check_plain_text_parity(GOOD_HTML, "Short text")
    assert low["parity_ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("inspect_images_and_links", {"html_content": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"subject": "Weekly Digest", "text": "Release summary"})
    assert mod.main(["--tool", "scan_spam_triggers", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["trigger_count"] == 0
