"""Unit tests for sync-cursor-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_pagination_pages,
    check_backfill_safety,
    compute_pagination_metrics,
    handle_tool_call,
    inspect_cursor_token,
)
from src.sync_cursor_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-sync-cursor-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_pagination_pages",
        "inspect_cursor_token",
        "check_backfill_safety",
        "compute_pagination_metrics",
    }


def test_audit_pagination_pages_clean() -> None:
    pages = [
        {"cursor_in": None, "next_cursor": "c1", "has_more": True, "items": [{"id": 1}, {"id": 2}]},
        {"cursor_in": "c1", "next_cursor": None, "has_more": False, "items": [{"id": 3}]},
    ]
    res = audit_pagination_pages(pages, sort_order="asc")
    assert res["passed"] is True
    assert res["unique_items"] == 3
    assert res["duplicate_count"] == 0
    assert res["inversion_count"] == 0


def test_audit_pagination_pages_duplicates_inversions_and_loop() -> None:
    pages = [
        {"cursor_in": "c1", "next_cursor": "c1", "has_more": True, "items": [{"id": 1}, {"id": 3}]},
        {"cursor_in": "c1", "next_cursor": None, "has_more": True, "items": [{"id": 2}, {"id": 3}]},
    ]
    res = audit_pagination_pages(pages, sort_order="asc")
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "SCA-PAG-003" in ids
    assert "SCA-PAG-004" in ids
    assert "SCA-PAG-005" in ids
    assert "SCA-PAG-008" in ids
    assert "SCA-PAG-009" in ids


def test_inspect_cursor_token_encode_decode_and_expiry() -> None:
    enc = inspect_cursor_token(
        action="encode",
        claims={"v": 1, "last_id": 500, "exp": 1700001000},
    )
    tok = enc["token"]
    ok = inspect_cursor_token(action="decode", token=tok, now=1700000500)
    assert ok["valid"] is True
    assert ok["remaining_seconds"] == 500

    exp = inspect_cursor_token(action="decode", token=tok, now=1700002000)
    assert exp["valid"] is False
    assert exp["expired"] is True


def test_inspect_cursor_token_malformed() -> None:
    bad = inspect_cursor_token(action="decode", token="%%%not-base64%%%")
    assert bad["valid"] is False
    assert "invalid_cursor_encoding" in bad["reason"]


def test_check_backfill_safety_gaps_and_watermark_regression() -> None:
    ok = check_backfill_safety([1, 2, 3, 4], checkpoints=[2, 4], expected_start=1, expected_end=4)
    assert ok["safe"] is True
    assert ok["missing_total"] == 0

    bad = check_backfill_safety([1, 2, 5, 5, 6], checkpoints=[4, 2], expected_start=1, expected_end=7)
    assert bad["safe"] is False
    assert bad["missing_total"] == 3
    assert bad["duplicate_count"] == 1
    assert bad["watermark_monotonic"] is False


def test_compute_pagination_metrics() -> None:
    pages = [
        {"items": [{"id": 1}, {"id": 2}]},
        {"items": [{"id": 2}, {"id": 3}]},
    ]
    m = compute_pagination_metrics(pages, target_page_size=4)
    assert m["total_items"] == 4
    assert m["unique_items"] == 3
    assert m["duplicate_waste_pct"] == 25.0
    assert m["recommended_page_size"] < 4


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_backfill_safety", {"synced_ids": [1, 2, 3]})
    assert res["safe"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
