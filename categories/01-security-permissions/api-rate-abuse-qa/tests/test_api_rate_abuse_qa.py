"""Tests for api-rate-abuse-qa plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-api-rate-abuse-qa"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/api-rate-abuse-qa"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_audit_endpoint_rules():
    good = handle_tool(
        "audit_endpoint_rules",
        {"endpoints": [{"path": "/login", "class": "auth", "rpm": 15, "burst": 4, "lockout_after": 5, "jitter": True, "challenge_hook": True}]},
    )
    assert good["result"]["compliant"] is True
    assert good["result"]["finding_count"] == 0

    bad = handle_tool(
        "audit_endpoint_rules",
        {"endpoints": [{"path": "/otp", "class": "otp", "rpm": 100, "burst": 20, "lockout_after": 0, "jitter": False}]},
    )
    assert bad["result"]["compliant"] is False
    assert bad["result"]["high_or_critical_count"] >= 2


def test_detect_credential_stuffing():
    events = [
        {"client": "198.51.100.7", "user": f"u{i}@example.org", "status": 401}
        for i in range(6)
    ]
    res = handle_tool("detect_credential_stuffing", {"events": events})
    assert res["ok"] is True
    assert res["result"]["abuse_detected"] is True
    assert len(res["result"]["flagged_clients"]) == 1


def test_detect_distributed_brute_force():
    events = [
        {"client": f"203.0.113.{i}", "user": "admin@example.org", "status": 401}
        for i in range(1, 5)
    ]
    res = handle_tool("detect_credential_stuffing", {"events": events})
    assert res["result"]["abuse_detected"] is True
    assert len(res["result"]["distributed_targets"]) == 1


def test_detect_enumeration_sequential():
    events = [
        {"client": "192.0.2.44", "path": f"/api/users/{100 + i}", "status": 404}
        for i in range(6)
    ]
    res = handle_tool("detect_enumeration", {"events": events})
    assert res["ok"] is True
    assert res["result"]["enumeration_detected"] is True
    assert res["result"]["suspects"][0]["enumeration_type"] == "sequential_id"


def test_simulate_lockout_backoff():
    res = handle_tool("simulate_lockout_backoff", {"attempts": 4, "base_sec": 10, "max_sec": 60, "jitter_pct": 0.2})
    assert res["ok"] is True
    sched = res["result"]["schedule"]
    assert sched[-1]["base_delay_sec"] == 60.0
    assert sched[0]["min_with_jitter_sec"] == 8.0


def test_recommend_endpoint_policy():
    res = handle_tool("recommend_endpoint_policy", {"endpoint_class": "otp"})
    assert res["ok"] is True
    assert res["result"]["recommended_policy"]["max_rpm"] == 6


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("recommend_endpoint_policy", {"endpoint_class": "bogus"})["ok"] is False
    assert handle_tool("simulate_lockout_backoff", {"attempts": 0})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "recommend_endpoint_policy", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "recommend_endpoint_policy", "--args", '{"endpoint_class":"auth"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["endpoint_class"] == "auth"
