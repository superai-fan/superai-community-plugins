"""Tests for email-bounce-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import email_bounce_sim as mod


def _events() -> list[dict]:
    return [
        {"address": "a@example.com", "type": "soft_bounce", "day": 1},
        {"address": "a@example.com", "type": "soft_bounce", "day": 2},
        {"address": "a@example.com", "type": "soft_bounce", "day": 4},
        {"address": "b@example.com", "type": "hard_bounce", "day": 2, "reason": "user_unknown"},
        {"address": "c@example.test", "type": "complaint", "day": 5},
        {"address": "d@example.com", "type": "soft_bounce", "day": 1},
        {"address": "d@example.com", "type": "delivered", "day": 3},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-email-bounce-sim"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_simulate_bounce_lifecycle_and_purge() -> None:
    sim = mod.simulate_bounce_lifecycle(_events(), current_day=100)
    by_addr = {r["address"]: r for r in sim["records"]}
    assert by_addr["a@example.com"]["state"] == "soft_suppressed"
    assert by_addr["b@example.com"]["state"] == "purged"
    assert by_addr["c@example.test"]["state"] == "complaint_blocked"
    assert by_addr["d@example.com"]["state"] == "active"


def test_evaluate_reactivation_gate() -> None:
    records = [
        {"address": "s1@example.com", "state": "soft_suppressed", "suppressed_day": 10, "verified_double_opt_in": True},
        {"address": "s2@example.com", "state": "soft_suppressed", "suppressed_day": 45, "verified_double_opt_in": False},
        {"address": "h1@example.com", "state": "hard_suppressed", "suppressed_day": 5, "verified_double_opt_in": True},
        {"address": "c1@example.com", "state": "complaint_blocked", "suppressed_day": 0, "verified_double_opt_in": True},
    ]
    res = mod.evaluate_reactivation_gate(records, current_day=50)
    by_addr = {d["address"]: d["verdict"] for d in res["decisions"]}
    assert by_addr["s1@example.com"] == "eligible"
    assert by_addr["s2@example.com"] == "hold"
    assert by_addr["h1@example.com"] == "blocked"
    assert by_addr["c1@example.com"] == "blocked"


def test_audit_complaint_spike() -> None:
    res = mod.audit_complaint_spike(_events(), total_sent_by_group={"example.com": 1000, "example.test": 100})
    by_grp = {g["group"]: g["status"] for g in res["groups"]}
    assert by_grp["example.test"] == "circuit_breaker"
    assert by_grp["example.com"] == "ok"


def test_classify_suppression_cohorts() -> None:
    sim = mod.simulate_bounce_lifecycle(_events(), current_day=20)
    coh = mod.classify_suppression_cohorts(sim["records"], current_day=20)
    assert coh["record_count"] == 4
    assert coh["by_age_bucket"]["8-30d"] == 3
    assert coh["by_domain"]["example.com"] == 3


def test_render_suppression_report_markdown() -> None:
    md = mod.render_suppression_report_markdown(_events(), current_day=20, title="Bounce Audit")
    assert "# Bounce Audit" in md["content"]
    assert "| soft_suppressed |" in md["content"]
    assert "| example.test |" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("simulate_bounce_lifecycle", {"events": [{"address": "a@example.com", "type": "bogus", "day": 1}]})["ok"] is False
    assert mod.handle_tool("audit_complaint_spike", {"events": _events(), "group_by": "invalid"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "simulate_bounce_lifecycle", "--args", json.dumps({"events": _events()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["address_count"] == 4
