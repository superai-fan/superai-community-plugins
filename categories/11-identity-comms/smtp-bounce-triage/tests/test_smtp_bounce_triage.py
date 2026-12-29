"""Tests for smtp-bounce-triage plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import smtp_bounce_triage as mod

SAMPLE_DSN = (
    "Reporting-MTA: dns; mail.example.com\n"
    "Arrival-Date: Thu, 26 Dec 2026 10:00:00 +0000\n\n"
    "Final-Recipient: rfc822; missing@example.test\n"
    "Action: failed\n"
    "Status: 5.1.1\n"
    "Remote-MTA: dns; mx.example.test\n"
    "Diagnostic-Code: smtp; 550 5.1.1 User unknown\n\n"
    "Final-Recipient: rfc822; full@example.test\n"
    "Action: delayed\n"
    "Status: 4.2.2\n"
    "Diagnostic-Code: smtp; 452 4.2.2 Mailbox full\n"
)


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-smtp-bounce-triage"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_classify_smtp_enhanced_categories() -> None:
    assert mod.classify_smtp_code("5.1.1", "User unknown")["category"] == "hard_user_unknown"
    assert mod.classify_smtp_code("4.2.2", "Mailbox full")["category"] == "mailbox_full"
    assert mod.classify_smtp_code("5.7.26", "DMARC fail")["category"] == "auth_block"
    assert mod.classify_smtp_code("4.7.0", "Rate limit exceeded")["category"] == "rate_limited"
    assert mod.classify_smtp_code("5.1.2", "Host not found")["category"] == "dns_domain_error"
    assert mod.classify_smtp_code("5.6.0", "Spam content rejected")["category"] == "content_rejected"
    assert mod.classify_smtp_code("2.0.0", "OK")["bounce_type"] == "none"


def test_parse_dsn_message() -> None:
    res = mod.parse_dsn_message(SAMPLE_DSN)
    assert res["metadata"]["reporting_mta"] == "dns; mail.example.com"
    assert res["recipient_count"] == 2
    assert res["recipients"][0]["recipient"] == "missing@example.test"
    assert res["recipients"][0]["classification"]["category"] == "hard_user_unknown"
    assert res["recipients"][1]["classification"]["category"] == "mailbox_full"


def test_evaluate_suppression_hard_and_soft_thresholds() -> None:
    hard = mod.evaluate_suppression("dead@example.test", [{"code": "5.1.1", "diagnostic": "User unknown"}])
    assert hard["decision"] == "suppress_permanently"

    auth = mod.evaluate_suppression("good@example.test", [{"code": "5.7.26", "diagnostic": "DMARC required"}])
    assert auth["decision"] == "temp_defer"

    soft_under = mod.evaluate_suppression("busy@example.test", [{"code": "4.2.2"}, {"code": "4.2.2"}], soft_bounce_limit=3)
    assert soft_under["decision"] == "temp_defer"

    soft_over = mod.evaluate_suppression("busy@example.test", [{"code": "4.2.2"}] * 3, soft_bounce_limit=3)
    assert soft_over["decision"] == "suppress_permanently"


def test_compute_bounce_metrics_health_thresholds() -> None:
    healthy = mod.compute_bounce_metrics(1000, [{"code": "5.1.1"}, {"code": "4.2.2"}])
    assert healthy["deliverability_health"] == "healthy"
    assert healthy["hard_bounce_rate_pct"] == 0.1

    critical = mod.compute_bounce_metrics(100, [{"code": "5.1.1"}] * 3)
    assert critical["deliverability_health"] == "critical"
    assert critical["hard_bounce_rate_pct"] == 3.0


def test_recommend_sender_actions_priority_order() -> None:
    bounces = [
        {"code": "4.2.2", "diagnostic": "Mailbox full"},
        {"code": "5.1.1", "diagnostic": "User unknown"},
        {"code": "5.7.26", "diagnostic": "DKIM failed"},
    ]
    res = mod.recommend_sender_actions(bounces)
    assert res["action_count"] == 3
    assert res["actions"][0]["category"] == "auth_block"
    assert res["actions"][1]["category"] == "hard_user_unknown"


def test_basic_smtp_code_fallback() -> None:
    res = mod.classify_smtp_code("550", "No such user here")
    assert res["basic_code"] == "550"
    assert res["category"] == "hard_user_unknown"
    assert res["suppress_immediately"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("classify_smtp_code", {"code": "not-a-code"})["ok"] is False
    assert mod.handle_tool("evaluate_suppression", {"recipient": "a@example.test", "events": [], "soft_bounce_limit": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"code": "5.1.1", "diagnostic": "User unknown"})
    assert mod.main(["--tool", "classify_smtp_code", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["category"] == "hard_user_unknown"
