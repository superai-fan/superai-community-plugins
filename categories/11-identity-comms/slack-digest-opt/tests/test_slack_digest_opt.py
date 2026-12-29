"""Tests for slack-digest-opt plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import slack_digest_opt as mod


def _events() -> list[dict]:
    items = [
        {"source": "ci-bot", "severity": "info", "hour_local": 2, "group_key": "build-1"},
        {"source": "ci-bot", "severity": "info", "hour_local": 3, "group_key": "build-1"},
        {"source": "ci-bot", "severity": "info", "hour_local": 10, "group_key": "build-2"},
        {"source": "ci-bot", "severity": "info", "hour_local": 11, "group_key": "build-2"},
        {"source": "pager", "severity": "critical", "hour_local": 1, "group_key": "inc-9"},
    ]
    for i in range(8):
        items.append({"source": "deploy-bot", "severity": "info", "hour_local": 14, "group_key": f"dep-{i}"})
    return items


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-slack-digest-opt"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_analyze_channel_noise() -> None:
    noise = mod.analyze_channel_noise(_events())
    assert noise["total_events"] == 13
    assert noise["quiet_hour_pings"] == 3
    assert noise["top_sources"][0]["source"] == "deploy-bot"


def test_estimate_rollup_savings() -> None:
    sav = mod.estimate_rollup_savings(_events())
    assert sav["raw_notifications"] == 13
    assert sav["pings_saved"] == 2
    assert sav["largest_group"] == 2


def test_optimize_digest_batching() -> None:
    opt = mod.optimize_digest_batching(_events(), daily_ping_budget=6)
    assert opt["within_budget"] is True
    by_src = {p["source"]: p["recommended_mode"] for p in opt["policies"]}
    assert by_src["pager"] == "realtime"
    assert by_src["deploy-bot"] == "daily_digest"


def test_score_alert_fatigue() -> None:
    fat = mod.score_alert_fatigue(_events(), daily_ping_budget=10)
    assert fat["fatigue_score"] > 50.0
    assert fat["risk_tier"] in {"medium", "high"}


def test_render_noise_markdown() -> None:
    md = mod.render_noise_markdown(_events(), daily_ping_budget=6, title="Noise Audit")
    assert "# Noise Audit" in md["content"]
    assert "`deploy-bot`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("analyze_channel_noise", {"events": []})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "estimate_rollup_savings", "--args", json.dumps({"events": _events()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["pings_saved"] == 2
