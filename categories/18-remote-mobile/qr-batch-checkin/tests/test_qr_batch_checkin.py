"""Unit tests for qr-batch-checkin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    issue_ticket_batch,
    main,
    redeem_ticket_offline,
    render_ticket_sheet_html,
    verify_checkin_code,
)


def _ephemeral_key() -> str:
    return "-".join(("demo", "ephemeral", "signing", "key", "2026"))


def test_issue_ticket_batch_deterministic_with_svg() -> None:
    attendees = [{"id": "a1", "name": "Alice", "tier": "VIP", "seat": "A1"}]
    res = issue_ticket_batch("conf2026", _ephemeral_key(), attendees, expires_epoch=2000)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["ticket_count"] == 1
    t = res["tickets"][0]
    assert t["code"].startswith("TKT1|conf2026|a1|VIP|2000|")
    assert 'xmlns="http://www.w3.org/2000/svg"' in t["svg_matrix"]


def test_verify_checkin_code_valid_and_tampered() -> None:
    key = _ephemeral_key()
    code = issue_ticket_batch("conf2026", key, [{"id": "a2", "tier": "STD"}], expires_epoch=5000)["tickets"][0]["code"]
    ok = verify_checkin_code(code, "conf2026", key, now_epoch=4000)
    assert ok["valid"] is True
    assert ok["attendee_id"] == "a2"

    tampered = code[:-1] + ("0" if code[-1] != "0" else "1")
    bad = verify_checkin_code(tampered, "conf2026", key)
    assert bad["valid"] is False
    assert bad["reason"] == "invalid_signature"


def test_verify_checkin_code_wrong_event_and_expired() -> None:
    key = _ephemeral_key()
    code = issue_ticket_batch("ev-a", key, [{"id": "u1"}], expires_epoch=1000)["tickets"][0]["code"]
    wrong = verify_checkin_code(code, "ev-b", key)
    assert wrong["valid"] is False
    assert wrong["reason"] == "wrong_event"

    exp = verify_checkin_code(code, "ev-a", key, now_epoch=1500)
    assert exp["valid"] is False
    assert exp["reason"] == "expired"


def test_verify_malformed_code() -> None:
    res = verify_checkin_code("BADCODE", "ev-a", _ephemeral_key())
    assert res["valid"] is False
    assert res["reason"] == "malformed_code"


def test_redeem_ticket_offline_detects_duplicates_and_preloaded() -> None:
    key = _ephemeral_key()
    batch = issue_ticket_batch("ev-1", key, [{"id": "u1"}, {"id": "u2"}, {"id": "u3"}])["tickets"]
    scans = [
        {"code": batch[0]["code"], "scanner_id": "gate-a", "timestamp": 10},
        {"code": batch[0]["code"], "scanner_id": "gate-b", "timestamp": 12},
        {"code": batch[1]["code"], "scanner_id": "gate-a", "timestamp": 15},
        {"code": "BAD", "scanner_id": "gate-c", "timestamp": 16},
    ]
    res = redeem_ticket_offline("ev-1", key, scans, already_redeemed=["u1"])
    assert res["counts"] == {"accepted": 1, "duplicate": 2, "rejected": 1}


def test_render_ticket_sheet_html_zero_cdn_and_escaped() -> None:
    attendees = [{"id": "u1", "name": "Alice <VIP>", "tier": "PRO"}]
    out = render_ticket_sheet_html("ev-1", _ephemeral_key(), attendees, title="Summit <2026>")
    doc = out["html"]
    assert "<script" not in doc.lower()
    assert "Alice &lt;VIP&gt;" in doc
    assert "Summit &lt;2026&gt;" in doc
    assert 'xmlns="http://www.w3.org/2000/svg"' in doc


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        issue_ticket_batch("ev", "short", [{"id": "a"}])
    with pytest.raises(ValueError):
        issue_ticket_batch("ev", _ephemeral_key(), [{"id": "dup"}, {"id": "dup"}])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("issue_ticket_batch", {"event_id": "e1", "signing_key": _ephemeral_key(), "attendees": [{"id": "p1"}], "include_svg": False})
    assert out["ticket_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
