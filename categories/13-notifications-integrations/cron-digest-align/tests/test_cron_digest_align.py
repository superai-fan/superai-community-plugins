"""Unit tests for superai-cron-digest-align."""

from __future__ import annotations

import pytest

from src.cron_digest_align import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_digest_cron,
    detect_send_collisions,
    handle_tool_call,
    main,
    recommend_utc_slot,
    render_alignment_matrix_md,
)


def test_audit_digest_cron_morning_and_quiet():
    regions = [
        {"name": "eu", "utc_offset_hours": 1, "weight": 1},
        {"name": "us-east", "utc_offset_hours": -5, "weight": 1},
    ]
    res = audit_digest_cron("0 8 * * 1-5", regions)
    assert res["quiet_hour_regions"] == ["us-east"]
    eu = next(r for r in res["regions"] if r["region"] == "eu")
    assert eu["local_time"] == "09:00"
    assert eu["slot_quality"] == "morning_ideal"


def test_audit_detects_weekend_shift():
    regions = [{"name": "cn", "utc_offset_hours": 8, "weight": 1}]
    res = audit_digest_cron("0 20 * * 1-5", regions)
    assert "cn" in res["weekend_shift_regions"]
    assert res["regions"][0]["day_shift"] == 1


def test_recommend_utc_slot_picks_morning_ideal():
    regions = [{"name": "cn", "utc_offset_hours": 8, "weight": 2}]
    rec = recommend_utc_slot(regions, minute=0, dow_expr="1-5")
    assert rec["best_slot"]["alignment_score"] == 100.0
    assert rec["best_slot"]["utc_hour"] in (0, 1, 2)


def test_detect_send_collisions_and_midnight_wrap():
    jobs = [
        {"id": "j1", "cron_utc": "55 23 * * 1-5"},
        {"id": "j2", "cron_utc": "0 0 * * 1-5"},
        {"id": "j3", "cron_utc": "0 12 * * 1-5"},
    ]
    res = detect_send_collisions(jobs, window_minutes=10)
    assert res["has_collisions"] is True
    assert res["collision_count"] == 1
    assert res["collisions"][0]["gap_minutes"] == 5


def test_detect_send_collisions_disjoint_days():
    jobs = [
        {"id": "a", "cron_utc": "0 9 * * 1"},
        {"id": "b", "cron_utc": "0 9 * * 3"},
    ]
    assert detect_send_collisions(jobs)["has_collisions"] is False


def test_render_alignment_matrix_md():
    regions = [{"name": "eu", "utc_offset_hours": 1}, {"name": "cn", "utc_offset_hours": 8}]
    doc = render_alignment_matrix_md("0 8 * * 1-5", regions, title="Global Digest")
    assert "# Global Digest" in doc["markdown"]
    assert "UTC+1" in doc["markdown"]
    assert "UTC+8" in doc["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_digest_cron("0 8 * *", [{"name": "eu"}])
    with pytest.raises(ValueError):
        recommend_utc_slot([], minute=0)
    with pytest.raises(ValueError):
        detect_send_collisions([])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-cron-digest-align"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_digest_cron", {"cron_utc": "0 9 * * 1-5", "regions": [{"name": "utc", "utc_offset_hours": 0}]})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
