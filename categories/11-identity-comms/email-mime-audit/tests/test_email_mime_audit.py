"""Tests for email-mime-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_mime_audit as mod

CLEAN_MIME = (
    "From: Alice <alice@example.com>\n"
    "To: Bob <bob@example.com>\n"
    "Date: Sat, 26 Dec 2026 10:00:00 +0000\n"
    "Message-ID: <m1@example.com>\n"
    "MIME-Version: 1.0\n"
    'Content-Type: multipart/alternative; boundary="bnd1"\n\n'
    "--bnd1\n"
    "Content-Type: text/plain; charset=utf-8\n\n"
    "Hello Bob!\n"
    "--bnd1\n"
    "Content-Type: text/html; charset=utf-8\n\n"
    "<p>Hello Bob!</p>\n"
    "--bnd1--\n"
)

RISKY_MIME = (
    "From: sender@example.test\n"
    'Content-Type: multipart/mixed; boundary="bnd2"\n\n'
    "--bnd2\n"
    "Content-Type: text/html; charset=utf-8\n\n"
    "<p>Alert</p><" + "script>alert(1)</" + "script>\n"
    "--bnd2\n"
    "Content-Type: application/pdf\n"
    'Content-Disposition: attachment; filename="invoice.pdf.exe"\n\n'
    "dummy-payload\n"
    "--bnd2--\n"
)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-mime-audit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_parse_mime_tree_multipart() -> None:
    res = mod.parse_mime_tree(CLEAN_MIME)
    assert res["is_multipart"] is True
    assert res["total_parts"] == 3
    assert len(res["tree"]["children"]) == 2


def test_audit_attachments_risky_double_ext_and_mismatch() -> None:
    res = mod.audit_attachments(RISKY_MIME)
    assert res["attachment_count"] == 1
    codes = {i["code"] for i in res["issues"]}
    assert "RISKY_ATTACHMENT_EXT" in codes
    assert "DOUBLE_EXTENSION_SPOOF" in codes


def test_audit_headers_and_long_lines() -> None:
    long_mime = "From: a@example.com\n" + ("X" * 1005) + "\n"
    res = mod.audit_headers_and_lines(long_mime)
    codes = {i["code"] for i in res["issues"]}
    assert "MISSING_DATE" in codes
    assert "MISSING_MESSAGE_ID" in codes
    assert "LINE_OVER_998" in codes


def test_check_body_balance_clean_and_html_only_script() -> None:
    clean = mod.check_body_balance(CLEAN_MIME)
    assert clean["has_text_plain"] is True
    assert clean["has_text_html"] is True
    assert clean["has_script_tag"] is False

    risky = mod.check_body_balance(RISKY_MIME)
    assert risky["has_script_tag"] is True
    codes = {i["code"] for i in risky["issues"]}
    assert "HTML_ONLY_BODY" in codes
    assert "HTML_SCRIPT_TAG" in codes


def test_audit_mime_message_scores_and_verdicts() -> None:
    good = mod.audit_mime_message(CLEAN_MIME)
    assert good["verdict"] == "pass"
    assert good["score"] == 100

    bad = mod.audit_mime_message(RISKY_MIME)
    assert bad["verdict"] == "block"
    assert bad["score"] < 40


def test_attachment_size_limit() -> None:
    res = mod.audit_attachments(RISKY_MIME, max_attachment_bytes=5)
    assert any(i["code"] == "ATTACHMENT_TOO_LARGE" for i in res["issues"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_mime_tree", {"raw_mime": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "audit_mime_message", "--args", json.dumps({"raw_mime": CLEAN_MIME})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["verdict"] == "pass"
