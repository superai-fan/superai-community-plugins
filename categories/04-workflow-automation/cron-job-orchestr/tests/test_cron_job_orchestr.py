"""Tests for cron-job-orchestr plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cron_job_orchestr as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-cron-job-orchestr"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True


def test_cron_match_and_next_runs() -> None:
    res = mod.handle_tool(
        "match_cron",
        {"expr": "*/15 9-17 * * 1-5", "timestamp": "2026-06-01T09:00:00+00:00", "count": 3},
    )
    assert res["ok"] is True
    assert res["result"]["matches"] is True
    assert res["result"]["next_runs"] == [
        "2026-06-01T09:15:00+00:00",
        "2026-06-01T09:30:00+00:00",
        "2026-06-01T09:45:00+00:00",
    ]


def test_schedule_plan_resolves_dependency_tags() -> None:
    jobs = [
        {"id": "report", "cron": "0 10 * * *", "depends_on": ["transformed"], "priority": 50},
        {"id": "extract", "cron": "0 9 * * *", "tags": ["raw"], "priority": 10},
        {"id": "transform", "cron": "0 9 * * *", "tags": ["transformed"], "depends_on": ["raw"], "priority": 20},
    ]
    res = mod.handle_tool("schedule_plan", {"jobs": jobs, "now": "2026-06-01T09:00:00+00:00"})
    assert res["ok"] is True
    assert res["result"]["execution_order"] == ["extract", "transform", "report"]

    due_res = mod.handle_tool("schedule_plan", {"jobs": jobs, "now": "2026-06-01T09:00:00+00:00", "due_only": True})
    assert due_res["result"]["execution_order"] == ["extract", "transform"]


def test_schedule_plan_detects_cycles_and_missing_deps() -> None:
    cyclic = [
        {"id": "a", "depends_on": ["b"]},
        {"id": "b", "depends_on": ["a"]},
    ]
    res = mod.handle_tool("schedule_plan", {"jobs": cyclic})
    assert res["ok"] is False
    assert "Cyclic dependency" in res["error"]

    missing = [{"id": "solo", "depends_on": ["nonexistent"]}]
    res2 = mod.handle_tool("schedule_plan", {"jobs": missing})
    assert res2["ok"] is False
    assert "Unresolved dependencies" in res2["error"]


def test_compute_backoff_deterministic_jitter() -> None:
    r1 = mod.handle_tool(
        "compute_backoff",
        {"attempts": 4, "base_seconds": 2.0, "cap_seconds": 10.0, "jitter_ratio": 0.25, "seed": 42},
    )
    r2 = mod.handle_tool(
        "compute_backoff",
        {"attempts": 4, "base_seconds": 2.0, "cap_seconds": 10.0, "jitter_ratio": 0.25, "seed": 42},
    )
    assert r1["ok"] is True
    assert r1["result"]["schedule"] == r2["result"]["schedule"]
    for row in r1["result"]["schedule"]:
        assert 0.0 <= row["delay_seconds"] <= 10.0
        assert row["jitter_min"] <= row["delay_seconds"] <= row["jitter_max"]
    assert r1["result"]["schedule"][3]["base_delay"] == 10.0


def test_record_run_ledger_and_retry_guidance() -> None:
    first = mod.handle_tool(
        "record_run",
        {
            "ledger": [],
            "entry": {"job_id": "sync", "status": "failed", "attempt": 1, "max_retries": 2, "seed": 7},
        },
    )
    assert first["ok"] is True
    assert first["result"]["record"]["should_retry"] is True
    assert first["result"]["record"]["retry_after_seconds"] is not None

    second = mod.handle_tool(
        "record_run",
        {
            "ledger": first["result"]["ledger"],
            "entry": {"job_id": "sync", "status": "success", "attempt": 2, "duration_ms": 120},
        },
    )
    assert second["ok"] is True
    assert second["result"]["summary"] == {"total": 2, "success": 1, "failed": 1, "skipped": 0}


def test_cli_main_and_error_handling(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert len(out["tools"]) == 4

    assert mod.main(["--tool", "unknown_op", "--args", "{}"]) == 1
    err = json.loads(capsys.readouterr().out)
    assert err["ok"] is False
