"""Tests for email-deliver-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_deliver_calc as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-deliver-calc"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_warmup_schedule_reaches_target() -> None:
    res = mod.generate_warmup_schedule(1000, start_volume=100, multiplier=2.0, max_days=20)
    assert res["reached_target"] is True
    assert res["schedule"][0]["daily_cap"] == 100
    assert res["schedule"][-1]["daily_cap"] == 1000
    assert res["readiness_day"] <= 6


def test_evaluate_warmup_health_proceed_hold_pause() -> None:
    ok = mod.evaluate_warmup_health([{"day": 1, "sent": 200, "bounces": 1, "complaints": 0, "opens": 80}])
    assert ok["recommended_action"] == "proceed"

    hold = mod.evaluate_warmup_health([{"day": 2, "sent": 200, "bounces": 5, "complaints": 0, "opens": 60}])
    assert hold["recommended_action"] == "hold"

    pause = mod.evaluate_warmup_health([{"day": 3, "sent": 500, "bounces": 2, "complaints": 2, "opens": 100}])
    assert pause["recommended_action"] == "pause"


def test_compute_hourly_pacing_even_and_bell() -> None:
    even = mod.compute_hourly_pacing(120, active_hours=12, peak_weight_curve="even")
    assert even["allocated_total"] == 120
    assert even["peak_hour_quota"] == 10

    bell = mod.compute_hourly_pacing(1200, active_hours=10, peak_weight_curve="business_bell")
    assert bell["allocated_total"] == 1200
    assert bell["hours"][4]["quota"] > bell["hours"][0]["quota"]


def test_estimate_readiness_day_ordering() -> None:
    res = mod.estimate_readiness_day(10000, start_volume=50, multiplier=1.5)
    p = res["profiles"]
    assert p["aggressive"]["readiness_day"] < p["standard"]["readiness_day"] < p["conservative"]["readiness_day"]


def test_render_warmup_markdown() -> None:
    md = mod.render_warmup_markdown(2000, start_volume=100, multiplier=2.0, title="Pool A Warmup")
    assert "# Pool A Warmup" in md["content"]
    assert "| Day | Daily Cap |" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("generate_warmup_schedule", {"target_daily_volume": 100, "multiplier": 1.0})["ok"] is False
    assert mod.handle_tool("compute_hourly_pacing", {"daily_volume": 100, "peak_weight_curve": "wave"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"target_daily_volume": 5000, "start_volume": 100})
    assert mod.main(["--tool", "estimate_readiness_day", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["custom_readiness_day"] is not None
