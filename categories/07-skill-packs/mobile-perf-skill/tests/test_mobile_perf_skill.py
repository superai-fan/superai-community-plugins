"""Tests for mobile-perf-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-mobile-perf-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: mobile-perf-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_startup_budget() -> None:
    ok_res = handle_tool("audit_startup_budget", {
        "cold_start_ms": 1200,
        "cold_budget_ms": 1800,
        "warm_start_ms": 350,
        "warm_budget_ms": 600,
        "init_phases": [{"name": "di", "duration_ms": 80, "on_main_thread": True}],
    })
    assert ok_res["ok"] is True and ok_res["result"]["status"] == "PASS"

    bad_res = handle_tool("audit_startup_budget", {
        "cold_start_ms": 2200,
        "cold_budget_ms": 1800,
        "init_phases": [{"name": "db_migrate", "duration_ms": 400, "on_main_thread": True, "blocking_io": True}],
    })
    assert bad_res["ok"] is True and bad_res["result"]["status"] == "BLOCKED"
    assert len(bad_res["result"]["blockers"]) == 2


def test_audit_frame_and_memory() -> None:
    good = handle_tool("audit_frame_and_memory", {
        "target_hz": 60,
        "p95_frame_ms": 13.5,
        "jank_pct": 0.9,
        "peak_memory_mb": 190,
        "memory_budget_mb": 300,
        "retained_leaks": 0,
    })
    assert good["ok"] is True and good["result"]["status"] == "PASS"

    bad = handle_tool("audit_frame_and_memory", {
        "target_hz": 120,
        "p95_frame_ms": 14.0,
        "jank_pct": 6.5,
        "peak_memory_mb": 340,
        "memory_budget_mb": 300,
        "retained_leaks": 2,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 4


def test_audit_battery_background() -> None:
    res = handle_tool("audit_battery_background", {
        "max_wakeups_per_hour": 6,
        "jobs": [
            {
                "name": "location_track",
                "wakeups_per_hour": 10,
                "batched": False,
                "exponential_backoff": False,
                "continuous_high_accuracy_gps": True,
            },
            {
                "name": "media_backup",
                "wakeups_per_hour": 4,
                "batched": True,
                "exponential_backoff": True,
                "heavy_transfer": True,
                "unmetered_only": False,
            },
        ],
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "BLOCKED"
    assert res["result"]["total_wakeups_per_hour"] == 14


def test_audit_offline_resilience() -> None:
    good = handle_tool("audit_offline_resilience", {
        "offline_read_cache": True,
        "write_queue_persistent": True,
        "retry_with_backoff_jitter": True,
        "conflict_strategy": "crdt",
        "payload_compression": True,
        "max_offline_queue_mb": 50,
    })
    assert good["ok"] is True and good["result"]["status"] == "PASS"
    assert good["result"]["resilience_score"] == 100

    bad = handle_tool("audit_offline_resilience", {
        "offline_read_cache": False,
        "write_queue_persistent": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_mobile_perf_report() -> None:
    rep = handle_tool("render_mobile_perf_report", {
        "app_name": "SuperReader",
        "startup": {"cold_start_ms": 1200, "warm_start_ms": 300},
        "frame_memory": {"target_hz": 60, "p95_frame_ms": 12.0, "jank_pct": 0.5, "peak_memory_mb": 180, "memory_budget_mb": 300},
        "battery_jobs": [{"name": "sync", "wakeups_per_hour": 2, "batched": True, "exponential_backoff": True}],
        "offline": {
            "offline_read_cache": True, "write_queue_persistent": True,
            "retry_with_backoff_jitter": True, "conflict_strategy": "last_write_wins",
            "payload_compression": True, "max_offline_queue_mb": 20,
        },
    })
    assert rep["ok"] is True
    assert rep["result"]["gate_status"] == "PASS"
    assert "Overall Gate: PASS" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing_tool", {})["ok"] is False
    assert handle_tool("audit_startup_budget", {"cold_start_ms": -10})["ok"] is False
    assert handle_tool("audit_frame_and_memory", {"target_hz": 75, "p95_frame_ms": 10, "peak_memory_mb": 100})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_startup_budget", "--args", json.dumps({"cold_start_ms": 900})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "PASS"
    assert main(["--tool", "audit_startup_budget", "--args", "{bad"]) == 2
