"""Tests for escalation-trig-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import escalation_trig_kit as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-escalation-trig-kit"
    assert manifest["slug"] == "escalation-trig-kit"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_escalation_triggers_bilingual() -> None:
    msgs = [
        {"role": "user", "content": "Production outage! This is unacceptable, third time asking."},
        {"role": "assistant", "content": "Checking now."},
        {"role": "user", "content": "再不解决就联系法务并要求退款。"},
    ]
    res = mod.score_escalation_triggers(msgs)
    assert res["should_escalate"] is True
    assert res["escalation_score"] >= 80
    assert {"urgency_outage", "frustration", "repeat_issue", "legal_regulatory", "churn_refund"}.issubset(
        set(res["categories_triggered"])
    )


def test_route_priority_tier_p1_and_p4() -> None:
    p1 = mod.route_priority_tier(
        [{"role": "user", "content": "System down, we will cancel my account today!"}],
        account_tier="enterprise",
        repeat_ticket_count=2,
    )
    assert p1["priority_tier"] == "P1"
    assert p1["target_queue"] == "incident-command"
    assert p1["response_sla_min"] == 15

    p4 = mod.route_priority_tier(
        [{"role": "user", "content": "Where can I download my monthly PDF receipt?"}],
        account_tier="standard",
    )
    assert p4["priority_tier"] == "P4"
    assert p4["should_escalate"] is False


def test_triage_thread_queue_orders_by_severity() -> None:
    threads = [
        {"thread_id": "T-LOW", "messages": [{"role": "user", "content": "Quick question about settings."}]},
        {"thread_id": "T-CRIT", "account_tier": "enterprise", "messages": [{"role": "user", "content": "Production outage and legal action pending!"}]},
        {"thread_id": "T-MED", "messages": [{"role": "user", "content": "This is unacceptable, still broken."}]},
    ]
    res = mod.triage_thread_queue(threads)
    assert res["thread_count"] == 3
    assert res["queue"][0]["thread_id"] == "T-CRIT"
    assert res["queue"][-1]["thread_id"] == "T-LOW"


def test_build_warm_handoff_note() -> None:
    note = mod.build_warm_handoff_note(
        "TKT-901",
        [{"role": "user", "content": "Second time asking for a full refund — please escalate to a manager."}],
        account_tier="pro",
    )
    assert note["thread_id"] == "TKT-901"
    assert note["priority_tier"] in ("P1", "P2")
    assert "repeat_issue" in note["categories_triggered"]
    assert "patience" in note["suggested_opening"]


def test_render_escalation_digest_queue_and_handoff() -> None:
    q = mod.triage_thread_queue([{"thread_id": "T1", "messages": [{"role": "user", "content": "Urgent outage"}]}])
    md_q = mod.render_escalation_digest(q, fmt="markdown", title="Ops Queue")
    assert "# Ops Queue" in md_q["rendered"]
    assert "| T1 |" in md_q["rendered"]

    note = mod.build_warm_handoff_note("T1", [{"role": "user", "content": "Urgent outage"}])
    js_n = mod.render_escalation_digest(note, fmt="json")
    assert json.loads(js_n["rendered"])["thread_id"] == "T1"


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("score_escalation_triggers", {"messages": []})["ok"] is False
    assert mod.handle_tool("route_priority_tier", {"messages": [{"role": "user", "content": "hi"}], "account_tier": "vip"})["ok"] is False
    assert mod.handle_tool("triage_thread_queue", {"threads": []})["ok"] is False
    assert mod.handle_tool("render_escalation_digest", {"payload": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "score_escalation_triggers",
        "--args", json.dumps({"messages": [{"role": "user", "content": "Production outage right now"}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "urgency_outage" in out["result"]["categories_triggered"]
