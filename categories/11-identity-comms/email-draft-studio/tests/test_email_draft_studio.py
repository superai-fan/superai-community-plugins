"""Tests for Email Draft Studio plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import email_draft_studio as mod


def test_generate_bilingual_templates() -> None:
    for tmpl in mod.TEMPLATES:
        en = mod.generate_email_draft(tmpl, "Jordan", "API Migration", lang="en", tone="formal")
        zh = mod.generate_email_draft(tmpl, "林工", "接口迁移", lang="zh", tone="warm")
        assert en["subject"] and "Jordan" in en["body"]
        assert zh["subject"] and "林工" in zh["body"]


def test_validate_rfc2822_headers_ok_and_injection() -> None:
    ok = mod.validate_rfc2822_headers({
        "From": "Alice <alice@example.com>",
        "To": "bob@example.org, carol@example.com",
        "Subject": "Project Update",
        "Message-ID": "<12345@example.com>",
    })
    assert ok["valid"] is True
    assert ok["errors"] == []

    bad = mod.validate_rfc2822_headers({
        "From": "alice@example.com",
        "To": "bob@example.org",
        "Subject": "Hi\r\nBcc: spy@example.net",
    })
    assert bad["valid"] is False
    assert any("CR/LF" in e for e in bad["errors"])


def test_adjust_tone_variants() -> None:
    urgent = mod.adjust_email_tone("Release Note", "Hi team,\n\nPlease review.", "urgent", lang="en")
    assert urgent["subject"].startswith("[URGENT]")
    assert "prioritize" in urgent["body"].lower()

    formal = mod.adjust_email_tone("Update", "Hey team,\nThanks for replying ASAP.", "formal", lang="en")
    assert "Dear" in formal["body"]
    assert "Thank you" in formal["body"]

    concise = mod.adjust_email_tone("Sync", "Hi,\n\nHope you are well.\n\nShip today.", "concise", lang="en")
    assert "Hope you" not in concise["body"]


def test_format_mime_preview_escapes_html() -> None:
    res = mod.format_mime_preview(
        from_addr="alice@example.com",
        to_addrs=["bob@example.org"],
        cc_addrs=["carol@example.com"],
        subject="Security Check",
        body="Hello <world> & team\n\nAll good.",
    )
    assert res["byte_length"] > 0
    assert "multipart/alternative" in res["mime_preview"]
    assert "&lt;world&gt; &amp; team" in res["mime_preview"]
    assert "<world>" not in res["mime_preview"].split("text/html")[1]


def test_handle_tool_errors() -> None:
    res = mod.handle_tool("generate_email_draft", {"template": "bad", "recipient": "A", "topic": "B"})
    assert res["ok"] is False

    bad_mime = mod.handle_tool(
        "format_mime_preview",
        {"from_addr": "invalid", "to_addrs": ["bob@example.org"], "subject": "Hi", "body": "Text"},
    )
    assert bad_mime["ok"] is False

    unk = mod.handle_tool("missing", {})
    assert unk["ok"] is False


def test_cli_list_and_run(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-email-draft-studio"
    assert len(listed["tools"]) == 4

    rc = mod.main([
        "--tool",
        "generate_email_draft",
        "--args",
        json.dumps({"template": "status-report", "recipient": "VP", "topic": "Sprint 4", "lang": "en"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "Sprint 4" in out["result"]["subject"]


def test_manifest_fields() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID
    assert data["slug"] == "email-draft-studio"
    assert data["category"] == "身份与通信"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
