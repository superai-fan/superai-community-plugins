"""Tests for pii-safe-transcript plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pii_safe_transcript as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _demo_token() -> str:
    return ("s" + "k-") + ("DemoOnlyTestValue" + "987654")


def _demo_ipv4() -> str:
    return ".".join(("203", "0", "113", "42"))


def _luhn_demo_card() -> str:
    # Synthetic Luhn-valid 16-digit test number built from parts
    return "-".join(("4111", "1111", "1111", "1111"))


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pii-safe-transcript"
    assert manifest["slug"] == "pii-safe-transcript"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_anonymize_transcript_consistent_and_clean() -> None:
    tok = _demo_token()
    ip = _demo_ipv4()
    card = _luhn_demo_card()
    raw = (
        f"Alice: Email alice@example.com or call +1-555-0101 about ORD-445566.\n"
        f"Bob: Alice, check https://example.com/status?id=1 from {ip} using {tok} and card {card}.\n"
        f"Alice: Re-sending alice@example.com for confirmation.\n"
    )
    res = mod.anonymize_transcript(transcript=raw, salt="unit-salt")
    anon = res["anonymized_transcript"]
    assert "alice@example.com" not in anon
    assert "+1-555-0101" not in anon
    assert tok not in anon
    assert ip not in anon
    assert card not in anon
    assert "ORD-445566" not in anon
    assert "Alice" not in anon
    assert res["redaction_counts"]["EMAIL"] == 2
    assert res["residual_audit"]["clean"] is True
    # Check deterministic coreference: same email placeholder appears twice
    email_ph = next(k for k, v in res["token_map"].items() if v == "alice@example.com")
    assert anon.count(email_ph) == 2


def test_deanonymize_roundtrip_restores_exact_text() -> None:
    raw = "Alice: Contact alice@example.com or +1-555-0199.\nBob: Got it, Alice!"
    anon_res = mod.anonymize_transcript(transcript=raw, salt="rt")
    restored = mod.deanonymize_transcript(text=anon_res["anonymized_transcript"], token_map=anon_res["token_map"])
    assert restored["restored_text"] == raw
    assert restored["unresolved_placeholders"] == []
    assert restored["restored_count"] >= 4


def test_anonymize_messages_preserve_domains() -> None:
    msgs = [
        {"role": "user", "speaker": "张三", "content": "请联系 zhang@example.com 访问 https://example.com/help"},
        {"role": "assistant", "speaker": "客服小李", "content": "好的张三，已收到 zhang@example.com。"},
    ]
    res = mod.anonymize_transcript(messages=msgs, preserve_domains=True)
    assert res["residual_audit"]["clean"] is True
    assert "example.com" in res["anonymized_messages"][0]["content"]
    assert "zhang@example.com" not in res["anonymized_messages"][0]["content"]
    assert res["anonymized_messages"][0]["speaker"].startswith("[SPEAKER_")


def test_audit_residual_pii_detects_leaks_without_echoing_raw() -> None:
    tok = _demo_token()
    leaked = f"Unmasked mail bob@example.com and token {tok}."
    audit = mod.audit_residual_pii(text=leaked)
    assert audit["clean"] is False
    assert audit["finding_count"] == 2
    assert all("*" in f["preview"] for f in audit["findings"])
    assert all("bob@example.com" not in f["preview"] for f in audit["findings"])


def test_pseudonymize_speakers_updates_mentions_and_reply_to() -> None:
    msgs = [
        {"role": "customer", "speaker": "Alice", "content": "Hi Bob, I need help."},
        {"role": "agent", "speaker": "Bob", "reply_to": "Alice", "content": "Sure Alice, checking now."},
    ]
    out = mod.pseudonymize_speakers(msgs)
    assert out["speaker_count"] == 2
    assert out["messages"][0]["speaker"] == "Customer_01"
    assert out["messages"][1]["speaker"] == "Agent_01"
    assert out["messages"][1]["reply_to"] == "Customer_01"
    assert "Customer_01" in out["messages"][1]["content"]


def test_generate_privacy_report_markdown_and_json() -> None:
    counts = {"EMAIL": 2, "PHONE": 1, "TOKEN": 1}
    audit = {"clean": True, "finding_count": 0, "risk_score": 0, "findings": []}
    md = mod.generate_privacy_report(counts, audit, fmt="markdown")
    assert "# Transcript Privacy Redaction Report" in md["rendered"]
    assert "PASS (0 findings)" in md["rendered"]

    js = mod.generate_privacy_report(counts, audit, fmt="json")
    parsed = json.loads(js["rendered"])
    assert parsed["total_redactions"] == 4
    assert parsed["residual_clean"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("anonymize_transcript", {})["ok"] is False
    assert mod.handle_tool("deanonymize_transcript", {"text": "x"})["ok"] is False
    assert mod.handle_tool("audit_residual_pii", {})["ok"] is False
    assert mod.handle_tool("generate_privacy_report", {"redaction_counts": {}, "residual_audit": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "audit_residual_pii",
        "--args", json.dumps({"text": "No sensitive data here."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["clean"] is True
