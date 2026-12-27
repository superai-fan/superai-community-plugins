"""Tests for email-warmup-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_warmup_plan as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-warmup-plan"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_build_warmup_schedule() -> None:
    sched = mod.build_warmup_schedule(10000, start_daily=100, profile="balanced", isp="mailbox-a")
    assert sched["reached_target"] is True
    assert sched["schedule"][0]["daily_cap"] == 100
    assert sched["schedule"][-1]["daily_cap"] == 10000
    assert sched["days_to_target"] < 15


def test_evaluate_warmup_checkpoint_actions() -> None:
    assert mod.evaluate_warmup_checkpoint(1000, bounces=5, complaints=0, opens=250)["action"] == "advance"
    assert mod.evaluate_warmup_checkpoint(1000, bounces=5, complaints=0, opens=50)["action"] == "hold"
    assert mod.evaluate_warmup_checkpoint(1000, bounces=22, complaints=1, opens=200)["action"] == "step_back"
    assert mod.evaluate_warmup_checkpoint(1000, bounces=60, complaints=5, opens=100)["action"] == "pause"


def test_compare_isp_ramps() -> None:
    comp = mod.compare_isp_ramps([
        {"isp": "fast-isp", "target_daily": 5000, "start_daily": 100, "profile": "aggressive"},
        {"isp": "slow-isp", "target_daily": 5000, "start_daily": 100, "profile": "conservative"},
    ])
    assert comp["isp_count"] == 2
    assert comp["slowest_isp"] == "slow-isp"
    assert comp["comparison"][0]["days_to_target"] < comp["comparison"][1]["days_to_target"]


def test_estimate_completion_day() -> None:
    est = mod.estimate_completion_day(8000, start_daily=100, profile="balanced")
    assert est["days_to_target"] >= 8
    assert est["cumulative_volume"] > 8000


def test_render_warmup_markdown() -> None:
    md = mod.render_warmup_markdown(2000, start_daily=100, isp="main-domain", title="Warmup Plan")
    assert "# Warmup Plan" in md["content"]
    assert "`main-domain`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("build_warmup_schedule", {"target_daily": 0})["ok"] is False
    assert mod.handle_tool("evaluate_warmup_checkpoint", {"sent": 100, "bounces": -1, "complaints": 0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "estimate_completion_day", "--args", json.dumps({"target_daily": 1000, "start_daily": 100})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["days_to_target"] >= 5
