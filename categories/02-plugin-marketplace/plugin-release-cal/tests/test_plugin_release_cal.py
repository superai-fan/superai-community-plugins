"""Tests for plugin-release-cal."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-release-cal"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_schedule_release_trains_skips_blackout() -> None:
    res = handle_tool(
        "schedule_release_trains",
        {
            "candidates": [
                {"plugin_id": "p-low", "priority": "low", "bump": "patch"},
                {"plugin_id": "p-crit", "priority": "critical", "bump": "minor"},
                {"plugin_id": "p-high", "priority": "high", "bump": "minor"},
                {"plugin_id": "p-med", "priority": "medium", "bump": "patch"},
            ],
            "start_date": "2026-12-01",
            "end_date": "2026-12-29",
            "cadence_days": 7,
            "max_per_train": 2,
            "blackouts": [{"name": "Year-End Freeze", "start": "2026-12-20", "end": "2026-12-31"}],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["summary"]["train_count"] == 3
    assert data["summary"]["scheduled_count"] == 4
    assert data["summary"]["skipped_date_count"] == 2
    first_train = [r["plugin_id"] for r in data["trains"][0]["releases"]]
    assert first_train == ["p-crit", "p-high"]


def test_schedule_release_trains_unscheduled_overflow() -> None:
    res = handle_tool(
        "schedule_release_trains",
        {
            "candidates": [{"plugin_id": f"p-{i}", "priority": "medium"} for i in range(4)],
            "start_date": "2026-12-01",
            "end_date": "2026-12-08",
            "cadence_days": 7,
            "max_per_train": 1,
        },
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["scheduled_count"] == 2
    assert res["result"]["summary"]["unscheduled_count"] == 2


def test_detect_freeze_conflicts_and_hotfix() -> None:
    res = handle_tool(
        "detect_freeze_conflicts",
        {
            "proposals": [
                {"plugin_id": "alpha", "date": "2026-12-25"},
                {"plugin_id": "beta", "date": "2026-12-25", "hotfix": True},
                {"plugin_id": "gamma", "date": "2026-12-19"},
                {"plugin_id": "delta", "date": "2026-12-15"},
            ],
            "blackouts": [{"name": "Holiday Freeze", "start": "2026-12-24", "end": "2026-12-31", "allow_hotfix": True}],
            "as_of_date": "2026-12-14",
            "min_lead_days": 3,
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert [a["plugin_id"] for a in data["approved"]] == ["beta"]
    conflict_map = {c["plugin_id"]: c["reasons"] for c in data["conflicts"]}
    assert "freeze_window:Holiday Freeze" in conflict_map["alpha"]
    assert "weekend_hold" in conflict_map["gamma"]
    assert any(r.startswith("lead_time_short") for r in conflict_map["delta"])


def test_compute_semver_velocity() -> None:
    res = handle_tool(
        "compute_semver_velocity",
        {
            "history": [
                {"plugin_id": "svc-a", "version": "1.0.0", "date": "2026-09-01"},
                {"plugin_id": "svc-a", "version": "1.1.0", "date": "2026-09-11"},
                {"plugin_id": "svc-a", "version": "1.1.1", "date": "2026-09-21"},
                {"plugin_id": "svc-a", "version": "2.0.0", "date": "2026-10-11"},
            ]
        },
    )
    assert res["ok"] is True
    stats = res["result"]["plugins"]["svc-a"]
    assert stats["bumps"] == {"major": 1, "minor": 1, "patch": 1, "prerelease_or_same": 0}
    assert stats["mean_interval_days"] == 13.3
    assert stats["median_interval_days"] == 10.0
    assert stats["stability_ratio"] == 0.667


def test_balance_maintenance_backlog() -> None:
    res = handle_tool(
        "balance_maintenance_backlog",
        {
            "backlog": [
                {"id": "bug-1", "severity": "critical", "age_days": 10, "effort": 2},
                {"id": "bug-2", "severity": "high", "age_days": 40, "effort": 1},
                {"id": "bug-3", "severity": "low", "age_days": 5, "effort": 2},
                {"id": "bug-4", "severity": "medium", "age_days": 20, "effort": 3},
            ],
            "trains": [
                {"train_id": "t1", "date": "2026-12-01", "capacity": 3},
                {"train_id": "t2", "date": "2026-12-08", "capacity": 3},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["allocated_items"] == 3
    assert res["result"]["summary"]["deferred_items"] == 1
    assert res["result"]["deferred"][0]["id"] == "bug-4"


def test_render_release_calendar_markdown() -> None:
    res = handle_tool(
        "render_release_calendar",
        {
            "candidates": [{"plugin_id": "demo-x", "priority": "high"}],
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
            "blackouts": [{"name": "Mid Freeze", "start": "2026-12-07", "end": "2026-12-09"}],
            "backlog": [{"id": "fix-1", "severity": "high", "effort": 1}],
            "title": "December Train Plan",
        },
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# December Train Plan" in md
    assert "demo-x" in md
    assert "Mid Freeze" in md
    assert "Backlog Allocation Summary" in md


def test_errors_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("schedule_release_trains", {"start_date": "2026-12-10", "end_date": "2026-12-01"})["ok"] is False
    assert handle_tool("compute_semver_velocity", {"history": [{"plugin_id": "a", "version": "bad", "date": "2026-12-01"}]})["ok"] is False
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5
    assert main(["--tool", "detect_freeze_conflicts", "--args", "{bad"]) == 2
    assert main(["--tool", "detect_freeze_conflicts", "--args", json.dumps({"proposals": [], "blackouts": []})]) == 0
