"""Tests for digest-cron-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import digest_cron_plan as mod


def _cohorts() -> list[dict]:
    return [
        {"id": "utc0", "tz_offset": 0, "users": 6000, "local_hour": 9},
        {"id": "utc1", "tz_offset": 1, "users": 3000, "local_hour": 10},
        {"id": "ny", "tz_offset": -5, "users": 2400, "local_hour": 9},
        {"id": "tokyo", "tz_offset": 9, "users": 1800, "local_hour": 9},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-digest-cron-plan"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_build_digest_schedule_alignment() -> None:
    res = mod.build_digest_schedule(_cohorts())
    assert res["total_users"] == 13200
    assert res["peak_users"] == 9000
    assert res["peak_hour_utc"] == 9
    assert res["hourly_buckets"][0] == 1800
    assert res["hourly_buckets"][14] == 2400


def test_smooth_delivery_spikes() -> None:
    sm = mod.smooth_delivery_spikes(_cohorts(), max_users_per_hour=3000, jitter_hours=2)
    assert sm["raw_peak_users"] == 9000
    assert sm["smoothed_peak_users"] == 3000
    assert sm["peak_reduction_pct"] == 66.67
    assert sum(sm["hourly_buckets"]) == 13200


def test_estimate_throughput_bounds() -> None:
    tp = mod.estimate_throughput_bounds([0, 9000, 1800], sla_minutes=15, msgs_per_worker_per_sec=5, batch_size=500)
    assert tp["peak_msgs_per_sec"] == 10.0
    assert tp["workers_needed"] == 2
    assert tp["peak_batches"] == 18


def test_audit_timezone_alignment() -> None:
    sm = mod.smooth_delivery_spikes(_cohorts(), max_users_per_hour=3000, jitter_hours=2)
    ok_audit = mod.audit_timezone_alignment(sm["assignments"], max_drift_hours=2)
    assert ok_audit["compliant"] is True
    strict_audit = mod.audit_timezone_alignment(sm["assignments"], max_drift_hours=0)
    assert strict_audit["compliant"] is False
    assert strict_audit["breach_count"] > 0


def test_render_schedule_markdown() -> None:
    md = mod.render_schedule_markdown(_cohorts(), max_users_per_hour=3000, jitter_hours=2, title="Global Digest")
    assert "# Global Digest" in md["content"]
    assert "| 09:00 |" in md["content"]
    assert "66.67%" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("build_digest_schedule", {"cohorts": [{"tz_offset": 20, "users": 100}]})["ok"] is False
    assert mod.handle_tool("smooth_delivery_spikes", {"cohorts": _cohorts(), "jitter_hours": 10})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_digest_schedule", "--args", json.dumps({"cohorts": _cohorts()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_users"] == 13200
