"""Tests for cron-overlap-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cron_overlap_audit as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cron-overlap-audit"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_expand_cron_steps_and_aliases() -> None:
    res = mod.expand_cron("0 */6 * * *", "2026-06-01T00:00:00+00:00", horizon_hours=24)
    assert res["run_count"] == 4

    dow = mod.expand_cron("30 9 * * MON-FRI", "2026-06-05T00:00:00+00:00", horizon_hours=96)
    # Fri, Mon (skips Sat/Sun)
    assert dow["run_count"] == 2


def test_detect_collisions_spots_spike() -> None:
    jobs = [
        {"id": "j1", "expr": "0 * * * *"},
        {"id": "j2", "expr": "0 * * * *"},
        {"id": "j3", "expr": "0 * * * *"},
    ]
    col = mod.detect_collisions(jobs, "2026-06-01T00:00:00+00:00", horizon_hours=4, max_concurrent=2)
    assert col["peak_concurrent"] == 3
    assert col["collision_minute_count"] == 4
    assert col["top_of_hour_job_count"] == 3


def test_check_blackout_windows() -> None:
    jobs = [{"id": "sync", "expr": "0 * * * *"}]
    bws = [{"name": "db-maint", "start_iso": "2026-06-01T02:00:00+00:00", "end_iso": "2026-06-01T04:00:00+00:00"}]
    res = mod.check_blackout_windows(jobs, bws, "2026-06-01T00:00:00+00:00", horizon_hours=6)
    assert res["impacted_run_count"] == 2
    assert res["impacted_jobs"] == ["sync"]


def test_suggest_stagger_eliminates_collisions() -> None:
    jobs = [
        {"id": "a", "expr": "0 * * * *"},
        {"id": "b", "expr": "0 * * * *"},
        {"id": "c", "expr": "0 * * * *"},
    ]
    st = mod.suggest_stagger(jobs, "2026-06-01T00:00:00+00:00", horizon_hours=4)
    assert st["peak_before"] == 3
    assert st["peak_after"] == 1
    assert st["collisions_after"] == 0


def test_audit_cron_suite_fail_and_pass() -> None:
    bad_jobs = [{"id": f"j{i}", "expr": "0 * * * *"} for i in range(4)]
    rep = mod.audit_cron_suite(bad_jobs, "2026-06-01T00:00:00+00:00", horizon_hours=4, max_concurrent=1)
    assert rep["verdict"] == "fail"
    codes = {f["code"] for f in rep["findings"]}
    assert {"cron_collisions", "thundering_herd_hour"}.issubset(codes)

    good = mod.audit_cron_suite(
        [{"id": "a", "expr": "5 * * * *"}, {"id": "b", "expr": "25 * * * *"}],
        "2026-06-01T00:00:00+00:00",
        horizon_hours=4,
        max_concurrent=1,
    )
    assert good["verdict"] == "pass"


def test_invalid_cron_rejected() -> None:
    assert mod.handle_tool("expand_cron", {"expr": "0 * *", "start_iso": "2026-06-01T00:00:00+00:00"})["ok"] is False
    assert mod.handle_tool("expand_cron", {"expr": "99 * * * *", "start_iso": "2026-06-01T00:00:00+00:00"})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"expr": "0 12 * * *", "start_iso": "2026-06-01T00:00:00+00:00", "horizon_hours": 24})
    assert mod.main(["--tool", "expand_cron", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["run_count"] == 1

    assert mod.main(["--tool", "expand_cron", "--args", "{bad"]) == 2
