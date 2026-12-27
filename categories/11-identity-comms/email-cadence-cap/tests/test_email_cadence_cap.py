"""Tests for email-cadence-cap plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_cadence_cap as mod


def _candidates() -> list[dict]:
    return [
        {"recipient": "a@example.com", "category": "digest", "hour_utc": 10, "tz_offset": 0},
        {"recipient": "b@example.com", "category": "digest", "hour_utc": 23, "tz_offset": 0},
        {"recipient": "c@example.com", "category": "promo", "hour_utc": 10, "tz_offset": 0},
        {"recipient": "d@example.com", "category": "security", "hour_utc": 3, "tz_offset": 0, "opted_out": True},
        {"recipient": "e@example.com", "category": "digest", "hour_utc": 10, "tz_offset": 0},
    ]


def _history() -> list[dict]:
    return [
        {"recipient": "c@example.com", "hours_ago": 2, "channel": "email"},
        {"recipient": "c@example.com", "hours_ago": 10, "channel": "push"},
        {"recipient": "e@example.com", "hours_ago": 1.5, "channel": "email"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-cadence-cap"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_evaluate_send_eligibility() -> None:
    res = mod.evaluate_send_eligibility(_candidates(), history=_history())
    verdicts = {d["recipient"]: d["verdict"] for d in res["decisions"]}
    assert verdicts == {
        "a@example.com": "send",
        "b@example.com": "defer",
        "c@example.com": "suppress",
        "d@example.com": "send",
        "e@example.com": "defer",
    }


def test_plan_send_schedule_shifts_quiet_hours() -> None:
    plan = mod.plan_send_schedule(_candidates(), history=_history())
    by_user = {s["recipient"]: s for s in plan["scheduled"]}
    assert by_user["b@example.com"]["scheduled_hour_utc"] == 8
    assert by_user["b@example.com"]["shift_hours"] == 9
    assert plan["skipped_count"] == 1


def test_audit_recipient_fatigue() -> None:
    fat = mod.audit_recipient_fatigue(_history() + [
        {"recipient": "c@example.com", "hours_ago": 40, "channel": "sms"},
        {"recipient": "c@example.com", "hours_ago": 60, "channel": "email"},
        {"recipient": "c@example.com", "hours_ago": 80, "channel": "email"},
    ])
    by_user = {r["recipient"]: r for r in fat["recipients"]}
    assert by_user["c@example.com"]["risk_tier"] == "high"
    assert by_user["e@example.com"]["risk_tier"] == "low"


def test_optimize_quiet_hours() -> None:
    cohort = [
        {"tz_offset": -5},
        {"tz_offset": 0},
        {"tz_offset": 1},
        {"tz_offset": 2},
    ]
    opt = mod.optimize_quiet_hours(cohort)
    assert opt["top_hours"][0]["reach_pct"] == 100.0
    assert 13 <= opt["best_hour_utc"] <= 16


def test_render_cadence_markdown() -> None:
    md = mod.render_cadence_markdown(_candidates(), history=_history(), title="Daily Cadence")
    assert "# Daily Cadence" in md["content"]
    assert "| a@example.com |" in md["content"]
    assert "Suppress: 1" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("evaluate_send_eligibility", {"candidates": [{"recipient": ""}]})["ok"] is False
    assert mod.handle_tool("optimize_quiet_hours", {"recipients": []})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "evaluate_send_eligibility", "--args", json.dumps({"candidates": _candidates()[:1]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["counts"]["send"] == 1
