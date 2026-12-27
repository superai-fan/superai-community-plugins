"""Tests for deprecation-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import deprecation_planner as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

ENTRIES = [
    {
        "symbol": "legacy_search",
        "kind": "tool",
        "deprecated_in": "1.2.0",
        "sunset_date": "2027-01-15",
        "replacement": "hybrid_search",
        "consumers": 10,
        "critical_consumers": 1,
    },
    {
        "symbol": "old_param",
        "kind": "param",
        "deprecated_in": "1.0.0",
        "sunset_date": "2026-12-20",
        "replacement": "",
        "consumers": 25,
        "critical_consumers": 2,
    },
    {
        "symbol": "v1_endpoint",
        "kind": "endpoint",
        "deprecated_in": "2.0.0",
        "sunset_date": "2027-06-01",
        "replacement": "v2_endpoint",
        "consumers": 2,
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-deprecation-planner"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_deprecation_entries_and_cycles() -> None:
    ok = mod.validate_deprecation_entries(ENTRIES)
    assert ok["valid"] is True
    assert ok["warning_count"] == 1

    bad = [
        {"symbol": "a", "deprecated_in": "bad", "sunset_date": "2027-13-01", "replacement": "b"},
        {"symbol": "b", "deprecated_in": "1.0.0", "sunset_date": "2027-02-01", "replacement": "a"},
    ]
    res = mod.validate_deprecation_entries(bad)
    assert res["valid"] is False
    assert any("circular replacement" in e for e in res["errors"])


def test_evaluate_sunset_timeline() -> None:
    res = mod.evaluate_sunset_timeline(ENTRIES, as_of_date="2026-12-26")
    assert res["summary"]["overdue"] == 1
    assert res["summary"]["sunset_imminent"] == 1
    assert res["summary"]["upcoming"] == 1
    assert res["entries"][0]["symbol"] == "old_param"


def test_compute_consumer_impact() -> None:
    res = mod.compute_consumer_impact(ENTRIES)
    assert res["entries"][0]["symbol"] == "old_param"
    assert res["entries"][0]["impact_tier"] == "critical"
    assert res["entries"][2]["impact_tier"] == "low"


def test_generate_notice_schedule() -> None:
    res = mod.generate_notice_schedule([ENTRIES[0]], as_of_date="2026-12-26")
    assert res["event_count"] == 5
    statuses = {e["milestone"]: e["status"] for e in res["schedule"]}
    assert statuses["T-90d"] == "missed"
    assert statuses["T-7d"] == "scheduled"
    assert statuses["sunset"] == "scheduled"


def test_render_deprecation_bulletin() -> None:
    res = mod.render_deprecation_bulletin(ENTRIES, as_of_date="2026-12-26", title="Q1 Sunsets")
    assert "# Q1 Sunsets" in res["markdown"]
    assert "`legacy_search`" in res["markdown"]
    assert "`overdue`" in res["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_consumer_impact", {"entries": ENTRIES})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_consumer_impact"

    assert mod.handle_tool("evaluate_sunset_timeline", {"entries": ENTRIES, "as_of_date": "not-a-date"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "evaluate_sunset_timeline", "--args", json.dumps({"entries": [ENTRIES[0]], "as_of_date": "2026-12-26"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["summary"]["sunset_imminent"] == 1

    assert mod.main(["--tool", "evaluate_sunset_timeline", "--args", "{bad"]) == 2
