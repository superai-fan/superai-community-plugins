"""Tests for channel-route-rules plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import channel_route_rules as mod


def _sample_rules() -> list[dict]:
    return [
        {
            "id": "crit_pager",
            "priority": 10,
            "match": {"severity": "critical"},
            "channels": ["pager", "chat"],
            "stop_on_match": True,
            "bypass_quiet_hours": True,
            "dedupe_seconds": 300,
            "throttle_per_hour": 5,
        },
        {
            "id": "api_warn",
            "priority": 20,
            "match": {"severity": ["warning", "high"], "service": "api-*"},
            "channels": ["email", "chat"],
            "quiet_hours": {"start": "22:00", "end": "08:00"},
            "throttle_per_hour": 1,
        },
        {
            "id": "fallback",
            "priority": 100,
            "match": {},
            "channels": ["email"],
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-channel-route-rules"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_routing_stop_and_fanout() -> None:
    crit = mod.evaluate_routing({"severity": "critical", "service": "api-gw"}, _sample_rules())
    assert crit["stopped_by"] == "crit_pager"
    assert crit["channels"] == ["pager", "chat"]

    warn = mod.evaluate_routing({"severity": "warning", "service": "api-auth"}, _sample_rules())
    assert warn["matched_rule_ids"] == ["api_warn", "fallback"]
    assert warn["channels"] == ["email", "chat"]


def test_simulate_delivery_dedupe_throttle_and_quiet_hours() -> None:
    events = [
        {"id": "e1", "severity": "critical", "service": "db", "timestamp": "2026-12-26T23:00:00Z"},
        {"id": "e2", "severity": "critical", "service": "db", "timestamp": "2026-12-26T23:02:00Z"},  # deduped
        {"id": "e3", "severity": "warning", "service": "api-1", "timestamp": "2026-12-26T10:00:00Z"},
        {"id": "e4", "severity": "warning", "service": "api-2", "timestamp": "2026-12-26T10:10:00Z"},  # throttled on api_warn, delivered on fallback
        {"id": "e5", "severity": "warning", "service": "api-3", "timestamp": "2026-12-26T23:30:00Z"},  # quiet hours on api_warn
    ]
    res = mod.simulate_delivery_trace(events, _sample_rules())
    by_id = {t["event_id"]: t for t in res["trace"]}
    assert by_id["e1"]["status"] == "delivered"
    assert by_id["e2"]["status"] == "deduped"
    assert "email" in by_id["e3"]["delivered_channels"]
    assert "chat" in by_id["e4"]["throttled_channels"]
    assert "chat" in by_id["e5"]["deferred_channels"]


def test_audit_dead_rules_detects_shadow_and_empty() -> None:
    rules = [
        {"id": "top", "priority": 1, "match": {"severity": "critical"}, "channels": ["pager"], "stop_on_match": True},
        {"id": "dead", "priority": 5, "match": {"severity": "critical", "service": "api"}, "channels": ["email"]},
        {"id": "empty", "priority": 10, "match": {"severity": "info"}, "channels": []},
    ]
    audit = mod.audit_dead_rules(rules)
    assert audit["clean"] is False
    assert audit["dead_rules"][0]["rule_id"] == "dead"
    assert audit["dead_rules"][0]["shadowed_by"] == "top"
    assert audit["empty_channel_rules"] == ["empty"]


def test_diff_routing_rules() -> None:
    base = _sample_rules()
    target = json.loads(json.dumps(base))
    target[0]["channels"].append("sms")
    target.append({"id": "new_r", "priority": 50, "match": {"team": "sec"}, "channels": ["chat"]})
    diff = mod.diff_routing_rules(base, target)
    assert diff["added_rules"] == ["new_r"]
    assert diff["modified_rules"][0]["id"] == "crit_pager"
    assert "channels" in diff["modified_rules"][0]["changed_fields"]


def test_explain_channel_matrix() -> None:
    mat = mod.explain_channel_matrix(_sample_rules())
    assert mat["channel_count"] == 3
    assert mat["channels"]["pager"]["has_throttling"] is True
    assert mat["channels"]["pager"]["has_dedupe"] is True
    assert "critical" in mat["severity_to_channels"]


def test_dict_operator_predicates() -> None:
    rules = [
        {
            "id": "pred",
            "priority": 1,
            "match": {"service": {"prefix": "pay-"}, "msg": {"contains": "timeout"}, "env": {"in": ["prod", "stage"]}},
            "channels": ["pager"],
        }
    ]
    ok = mod.evaluate_routing({"service": "pay-core", "msg": "DB Timeout hit", "env": "prod"}, rules)
    assert ok["matched"] is True
    no = mod.evaluate_routing({"service": "pay-core", "msg": "DB Timeout hit", "env": "dev"}, rules)
    assert no["matched"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_routing", {"event": {}, "rules": [{"id": "a", "channels": []}, {"id": "a", "channels": []}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"event": {"severity": "critical"}, "rules": _sample_rules()})
    assert mod.main(["--tool", "evaluate_routing", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["stopped_by"] == "crit_pager"
