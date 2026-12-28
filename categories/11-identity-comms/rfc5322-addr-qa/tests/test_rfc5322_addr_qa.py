"""Tests for rfc5322-addr-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rfc5322_addr_qa as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rfc5322-addr-qa"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_parse_address_list_with_group_and_quotes() -> None:
    hdr = '"Doe, Alice" <alice@example.com>, OpsTeam: bob@example.test, carol@example.local;'
    parsed = mod.parse_address_list(hdr)
    assert parsed["mailbox_count"] == 3
    assert parsed["group_count"] == 1
    assert parsed["mailboxes"][0]["display_name"] == "Doe, Alice"
    assert parsed["groups"][0]["members"] == ["bob@example.test", "carol@example.local"]


def test_validate_address_entry_quoted_and_unicode() -> None:
    quoted = mod.validate_address_entry('"john.doe"@example.com')
    assert quoted["valid"] is True
    assert quoted["is_quoted_local"] is True

    utf8 = mod.validate_address_entry("用户@example.com")
    assert utf8["valid"] is True
    assert utf8["requires_smtputf8"] is True

    bad = mod.validate_address_entry("bad..dot@example.com")
    assert bad["valid"] is False


def test_detect_display_spoofing() -> None:
    # Cyrillic 'а' mixed with Latin 'lice'
    hdr = '"ceo@example.com" <attacker@evil.test>, "\u0430lice" <other@example.test>, "Support Desk" <x@untrusted.test>'
    res = mod.detect_display_spoofing(hdr, protected_domains=["example.com"], protected_names=["support desk"])
    assert res["spoof_suspected"] is True
    assert res["alert_count"] == 3
    all_flags = {f for a in res["alerts"] for f in a["flags"]}
    assert {"embedded_different_email", "mixed_script_display_name", "protected_name_domain_mismatch"}.issubset(all_flags)


def test_format_canonical_header() -> None:
    res = mod.format_canonical_header([
        {"display_name": "Doe, Alice", "address": "alice@example.com"},
        {"display_name": "Bob", "address": "bob@example.test"},
    ])
    assert res["header"] == '"Doe, Alice" <alice@example.com>, Bob <bob@example.test>'


def test_render_addr_audit_markdown() -> None:
    md = mod.render_addr_audit_markdown("Alice <alice@example.com>", title="Header Check")
    assert "# Header Check" in md["content"]
    assert "`alice@example.com`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("parse_address_list", {"header": "  "})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "parse_address_list", "--args", json.dumps({"header": "Alice <alice@example.com>"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["mailbox_count"] == 1
