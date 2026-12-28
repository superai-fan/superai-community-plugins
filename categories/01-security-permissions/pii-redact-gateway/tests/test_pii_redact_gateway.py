"""Tests for pii-redact-gateway plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pii_redact_gateway as mod


def _make_cn_id(body17: str) -> str:
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    checks = "10X98765432"
    check = checks[sum(int(d) * w for d, w in zip(body17, weights)) % 11]
    return body17 + check


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pii-redact-gateway"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "安全与权限"
    assert manifest["zero_trust_verified"] is True


def test_redact_and_restore_roundtrip() -> None:
    cn_id = _make_cn_id("11010119900307123")
    phone = "13800138000"
    email = "alice@example.com"
    ipv4 = "203.0.113.42"
    # Luhn-valid synthetic test card number (standard test sequence).
    card = "4111111111111111"
    src = f"联系人电话 {phone}，身份证 {cn_id}，邮箱 {email}，卡号 {card}，IP {ipv4}，内部代号 星辰计划。"
    res = mod.redact_pii(src, custom_words=["星辰计划"])
    red = res["redacted_text"]
    assert phone not in red
    assert cn_id not in red
    assert email not in red
    assert card not in red
    assert ipv4 not in red
    assert "星辰计划" not in red
    assert res["stats"]["CN_ID"] == 1
    assert res["stats"]["BANK_CARD"] == 1
    assert res["stats"]["CUSTOM"] == 1

    restored = mod.restore_pii(red, res["vault"])
    assert restored["restored_text"] == src
    assert restored["missing_tokens"] == []
    assert restored["restored_count"] == 6


def test_consistent_vault_reuse_across_calls() -> None:
    r1 = mod.redact_pii("Email bob@example.org once.")
    r2 = mod.redact_pii("Email bob@example.org and carol@example.org.", vault=r1["vault"])
    assert "[EMAIL_1]" in r2["redacted_text"]
    assert "[EMAIL_2]" in r2["redacted_text"]
    assert r2["vault"]["[EMAIL_1]"] == "bob@example.org"


def test_checksum_rejects_invalid_ids_and_cards() -> None:
    bad_id = _make_cn_id("11010119900307123")[:-1] + "0"
    if mod.is_valid_cn_id(bad_id):
        bad_id = bad_id[:-1] + "1"
    assert mod.is_valid_cn_id(bad_id) is False
    assert mod.is_valid_luhn("4111111111111112") is False
    assert mod.is_valid_ipv4("999.0.1.1") is False

    res = mod.detect_pii(f"bad_id={bad_id} bad_ip=300.1.1.1")
    assert res["total_detected"] == 0


def test_detect_hides_raw_values() -> None:
    raw = "alice@example.com"
    res = mod.detect_pii(f"Reach {raw} or (415) 555-0199")
    assert res["total_detected"] == 2
    serialized = json.dumps(res)
    assert raw not in serialized
    assert "(415) 555-0199" not in serialized


def test_restore_reports_missing_tokens_and_errors() -> None:
    out = mod.restore_pii("Hello [EMAIL_1] and [EMAIL_9]", {"[EMAIL_1]": "a@example.com"})
    assert out["restored_text"] == "Hello a@example.com and [EMAIL_9]"
    assert out["missing_tokens"] == ["[EMAIL_9]"]
    assert mod.handle_tool("redact_pii", {"text": "hi", "entities": ["NOPE"]})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3
    assert mod.main(["--tool", "detect_pii", "--args", json.dumps({"text": "dev@example.com"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["total_detected"] == 1
