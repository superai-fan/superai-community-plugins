"""Tests for data-mask-synth plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import data_mask_synth as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-data-mask-synth"
    assert manifest["slug"] == "data-mask-synth"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_generate_luhn_card_deterministic_and_valid() -> None:
    c1 = mod.generate_luhn_card("order-42", prefix="400000", length=16)
    c2 = mod.generate_luhn_card("order-42", prefix="400000", length=16)
    assert c1 == c2
    assert c1["luhn_valid"] is True
    assert mod.is_luhn_valid(c1["number"]) is True
    assert len(c1["number"]) == 16
    assert c1["number"].startswith("400000")


def test_mask_text_synthetic_tokenize_redact() -> None:
    card = mod.generate_luhn_card("sample-pan")["formatted"]
    raw = f"Email alice.doe@example.org, phone +1-555-0188, id 123-45-6789, card {card}, dob 1991-06-15."
    syn = mod.mask_text(raw, salt="s1", mode="synthetic")
    assert syn["total_replacements"] == 5
    assert "alice.doe@example.org" not in syn["masked_text"]
    assert "+1-555-01" in syn["masked_text"]
    assert "123-45-6789" not in syn["masked_text"]
    assert "1991-06-15" not in syn["masked_text"]

    # Deterministic repeatability with same salt
    syn2 = mod.mask_text(raw, salt="s1", mode="synthetic")
    assert syn["masked_text"] == syn2["masked_text"]

    tok = mod.mask_text(raw, salt="s1", mode="tokenize")
    assert "TOK_EMAIL_" in tok["masked_text"]
    assert "TOK_CARD_" in tok["masked_text"]

    red = mod.mask_text(raw, salt="s1", mode="redact")
    assert "[REDACTED_EMAIL]" in red["masked_text"]
    assert "[REDACTED_PHONE]" in red["masked_text"]
    assert "[REDACTED_CARD]" in red["masked_text"]


def test_mask_records_preserves_consistency_and_audits() -> None:
    records = [
        {"user_id": "U-1001", "full_name": "Jordan Lee", "email": "jordan@example.com", "phone": "+1-555-0142", "birth_date": "1990-02-03"},
        {"user_id": "U-1002", "full_name": "Jordan Lee", "email": "jordan@example.com", "phone": "+1-555-0143", "birth_date": "1992-07-08"},
    ]
    res = mod.mask_records(records, salt="qa-salt", mode="synthetic")
    assert res["records_processed"] == 2
    assert res["total_fields_masked"] == 10
    r0, r1 = res["masked_records"]
    assert r0["email"] == r1["email"]
    assert r0["full_name"] == r1["full_name"]
    assert r0["phone"] != r1["phone"]
    assert r0["email"] != "jordan@example.com"


def test_mask_records_skip_rule() -> None:
    res = mod.mask_records(
        [{"user_id": "PUB-1", "email": "a@example.org"}],
        field_rules={"user_id": "skip"},
        salt="x",
    )
    assert res["masked_records"][0]["user_id"] == "PUB-1"
    assert res["masked_records"][0]["email"] != "a@example.org"


def test_generate_synthetic_records() -> None:
    out1 = mod.generate_synthetic_records(5, seed="seed-a")
    out2 = mod.generate_synthetic_records(5, seed="seed-a")
    assert out1 == out2
    assert out1["count"] == 5
    for rec in out1["records"]:
        assert rec["phone"].startswith("+1-555-01")
        assert rec["email"].endswith(("@example.com", "@example.org", "@sandbox.test"))
        assert rec["test_card_luhn_valid"] is True


def test_verify_masked_detects_leaks_and_clean_pass() -> None:
    originals = ["alice@example.org", "123-45-6789"]
    clean = mod.mask_text("Contact alice@example.org ref 123-45-6789", salt="z", mode="redact")["masked_text"]
    ok = mod.verify_masked(originals, clean, check_patterns=True)
    assert ok["zero_residual_leaks"] is True
    assert ok["verdict"] == "pass"

    dirty = mod.verify_masked(originals, "Leaked alice@example.org here", check_patterns=False)
    assert dirty["zero_residual_leaks"] is False
    assert dirty["verdict"] == "fail"
    assert dirty["leaked_values"] == ["alice@example.org"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("mask_text", {"text": "hi", "mode": "bad"})["ok"] is False
    assert mod.handle_tool("generate_synthetic_records", {"count": 0})["ok"] is False
    assert mod.handle_tool("generate_luhn_card", {"seed": ""})["ok"] is False

    out = mod.handle_tool("mask_text", {"text": "user@example.com", "mode": "redact"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "mask_text"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_synthetic_records", "--args", json.dumps({"count": 2, "seed": "cli"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 2
    assert mod.main(["--tool", "mask_text", "--args", "{bad"]) == 2
