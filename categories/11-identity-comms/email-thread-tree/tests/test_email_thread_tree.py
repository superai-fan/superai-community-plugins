"""Tests for email-thread-tree plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_thread_tree as mod

MSG1 = (
    "Message-ID: <m1@example.com>\n"
    "From: Alice <alice@example.com>\n"
    "To: Bob <bob@example.com>\n"
    "Subject: Release Plan\n"
    "Date: Sat, 26 Dec 2026 10:00:00 +0000\n"
    "Authentication-Results: mx.example.com; spf=pass; dkim=pass; dmarc=pass\n"
)
MSG2 = (
    "Message-ID: <m2@example.com>\n"
    "In-Reply-To: <m1@example.com>\n"
    "References: <m1@example.com>\n"
    "From: Bob <bob@example.com>\n"
    "To: Alice <alice@example.com>\n"
    "Subject: Re: Release Plan\n"
    "Date: Sat, 26 Dec 2026 10:30:00 +0000\n"
)
MSG3 = (
    "Message-ID: <m3@example.com>\n"
    "In-Reply-To: <m2@example.com>\n"
    "References: <m1@example.com> <m2@example.com>\n"
    "From: Carol <carol@example.test>\n"
    "To: Alice <alice@example.com>, Bob <bob@example.com>\n"
    "Subject: Re: Re: Release Plan\n"
    "Date: Sat, 26 Dec 2026 11:00:00 +0000\n"
)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-thread-tree"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_email_headers_fields_and_auth() -> None:
    res = mod.parse_email_headers(MSG1)
    assert res["message_id"] == "m1@example.com"
    assert res["from"]["address"] == "alice@example.com"
    assert res["auth_results"] == {"spf": "pass", "dkim": "pass", "dmarc": "pass"}
    assert res["date_iso"] == "2026-12-26T10:00:00Z"


def test_build_thread_tree_depth_and_order() -> None:
    tree = mod.build_thread_tree([MSG3, MSG1, MSG2])
    assert tree["message_count"] == 3
    assert tree["root_count"] == 1
    assert tree["max_depth"] == 2
    root = tree["trees"][0]
    assert root["message_id"] == "m1@example.com"
    assert root["children"][0]["children"][0]["message_id"] == "m3@example.com"


def test_build_thread_tree_orphan_reply() -> None:
    orphan = (
        "Message-ID: <o1@example.com>\n"
        "In-Reply-To: <missing@example.com>\n"
        "From: bob@example.com\n"
        "Subject: Re: Lost\n"
    )
    tree = mod.build_thread_tree([orphan])
    assert tree["orphan_replies"] == ["o1@example.com"]


def test_detect_spoofing_cues_clean_and_suspicious() -> None:
    clean = mod.detect_spoofing_cues(MSG1)
    assert clean["risk_level"] == "none"

    spoofed = (
        "Message-ID: <s1@evil.test>\n"
        "From: \"ceo@example.com\" <attacker@other.test>\n"
        "Reply-To: collect@third.test\n"
        "Return-Path: <bounce@fourth.test>\n"
        "Authentication-Results: mx.example.com; dmarc=fail; spf=fail\n"
    )
    res = mod.detect_spoofing_cues(spoofed)
    assert res["risk_level"] == "high"
    codes = {c["code"] for c in res["cues"]}
    assert "REPLY_TO_DOMAIN_MISMATCH" in codes
    assert "DISPLAY_NAME_EMAIL_SPOOF" in codes
    assert "DMARC_AUTH_FAILURE" in codes
    assert "RETURN_PATH_MISMATCH" in codes


def test_summarize_thread_timeline() -> None:
    res = mod.summarize_thread_timeline([MSG1, MSG2, MSG3])
    assert res["participant_count"] == 3
    assert res["subject_count"] == 1
    assert res["duration_minutes"] == 60.0
    assert res["max_gap_minutes"] == 30.0


def test_render_thread_markdown() -> None:
    md = mod.render_thread_markdown([MSG1, MSG2, MSG3], title="Release Discussion")
    assert "# Release Discussion" in md["content"]
    assert "Max Depth: 2" in md["content"]
    assert "  - `2026-12-26T10:30:00Z`" in md["content"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_email_headers", {"raw_headers": ""})["ok"] is False
    assert mod.handle_tool("build_thread_tree", {"messages": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_email_headers", "--args", json.dumps({"raw_headers": MSG1})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["message_id"] == "m1@example.com"
