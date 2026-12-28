"""Tests for pager-fatigue-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pager_fatigue_calc as mod


def _alerts() -> list[dict]:
    return [
        {"rule": "cpu_spike", "timestamp": "2026-12-26T23:00:00Z", "actionable": False, "state": "firing"},
        {"rule": "cpu_spike", "timestamp": "2026-12-26T23:02:00Z", "actionable": False, "state": "resolved"},
        {"rule": "cpu_spike", "timestamp": "2026-12-26T23:04:00Z", "actionable": False, "state": "firing"},
        {"rule": "cpu_spike", "timestamp": "2026-12-26T23:06:00Z", "actionable": False, "state": "resolved"},
        {"rule": "cpu_spike", "timestamp": "2026-12-26T23:08:00Z", "actionable": False, "state": "firing"},
        {"rule": "db_down", "timestamp": "2026-12-26T11:00:00Z", "actionable": True, "state": "firing"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pager-fatigue-calc"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_analyze_alert_noise_critical_band() -> None:
    res = mod.analyze_alert_noise(_alerts(), storm_window_seconds=600)
    assert res["total_pages"] == 6
    assert res["duplicate_storm_count"] == 4
    assert res["actionable_count"] == 1
    assert res["band"] == "critical"


def test_detect_flapping_rules() -> None:
    res = mod.detect_flapping_rules(_alerts(), min_transitions=4)
    assert res["flapping_count"] == 1
    assert res["flapping_rules"][0]["rule"] == "cpu_spike"
    assert res["flapping_rules"][0]["transitions"] == 4


def test_rank_noisy_alerts_recommends_mute() -> None:
    res = mod.rank_noisy_alerts(_alerts(), top_n=5)
    assert res["top_noisy"][0]["rule"] == "cpu_spike"
    assert res["top_noisy"][0]["recommendation"] == "mute_or_delete"
    assert res["top_noisy"][1]["recommendation"] == "keep"


def test_simulate_tuning_impact() -> None:
    sim = mod.simulate_tuning_impact(_alerts(), mute_rules=["cpu_spike"])
    assert sim["original_pages"] == 6
    assert sim["muted_removed"] == 5
    assert sim["projected_pages"] == 1


def test_render_fatigue_markdown() -> None:
    md = mod.render_fatigue_markdown(_alerts(), title="Weekly Fatigue")
    assert "# Weekly Fatigue" in md["content"]
    assert "| cpu_spike |" in md["content"]
    assert "## Flapping Rules" in md["content"]


def test_empty_alerts_healthy() -> None:
    assert mod.analyze_alert_noise([])["band"] == "healthy"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("detect_flapping_rules", {"alerts": [], "min_transitions": 1})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "analyze_alert_noise", "--args", json.dumps({"alerts": _alerts()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_pages"] == 6
