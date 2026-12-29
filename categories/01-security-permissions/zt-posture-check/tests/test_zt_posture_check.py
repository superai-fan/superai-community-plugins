"""Tests for zt-posture-check plugin."""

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

HEALTHY_DEVICE = {
    "device_id": "dev-01",
    "disk_encrypted": True,
    "mfa_bound": True,
    "os_patch_lag_days": 3,
    "firewall_enabled": True,
    "edr_healthy": True,
    "cert_age_days": 10,
    "screen_lock_enabled": True,
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-zt-posture-check"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/zt-posture-check"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_score_device_posture_full():
    res = handle_tool("score_device_posture", {"device": HEALTHY_DEVICE})
    assert res["ok"] is True
    assert res["result"]["score"] == 100.0
    assert res["result"]["failed_signals"] == []


def test_evaluate_access_decision_verdicts():
    allow = handle_tool("evaluate_access_decision", {"device": HEALTHY_DEVICE, "resource_tier": "critical"})
    assert allow["result"]["verdict"] == "allow"

    step_up_dev = dict(HEALTHY_DEVICE, mfa_bound=False)
    step_up = handle_tool("evaluate_access_decision", {"device": step_up_dev, "resource_tier": "medium"})
    assert step_up["result"]["verdict"] == "step_up"

    deny_dev = dict(HEALTHY_DEVICE, edr_healthy=False)
    deny = handle_tool("evaluate_access_decision", {"device": deny_dev, "resource_tier": "high"})
    assert deny["result"]["verdict"] == "deny"


def test_compromised_device_always_denied():
    bad = dict(HEALTHY_DEVICE, jailbroken=True)
    res = handle_tool("evaluate_access_decision", {"device": bad, "resource_tier": "low"})
    assert res["result"]["verdict"] == "deny"
    assert res["result"]["score"] == 0.0


def test_generate_remediation_steps():
    dev = dict(HEALTHY_DEVICE, disk_encrypted=False, os_patch_lag_days=60)
    res = handle_tool("generate_remediation_steps", {"device": dev, "resource_tier": "high"})
    assert res["ok"] is True
    assert res["result"]["step_count"] == 2
    sigs = {s["signal"] for s in res["result"]["steps"]}
    assert sigs == {"disk_encryption", "os_patch_lag"}


def test_summarize_fleet_posture():
    fleet = [HEALTHY_DEVICE, dict(HEALTHY_DEVICE, device_id="dev-02", disk_encrypted=False)]
    res = handle_tool("summarize_fleet_posture", {"devices": fleet, "resource_tier": "high"})
    assert res["ok"] is True
    d = res["result"]
    assert d["device_count"] == 2
    assert d["allow_rate_pct"] == 50.0
    assert d["verdict_counts"]["allow"] == 1
    assert d["verdict_counts"]["deny"] == 1


def test_get_posture_policy():
    res = handle_tool("get_posture_policy", {"resource_tier": "critical"})
    assert res["ok"] is True
    assert res["result"]["policy"]["allow_score"] == 92


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("get_posture_policy", {"resource_tier": "invalid"})["ok"] is False
    assert handle_tool("summarize_fleet_posture", {"devices": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "get_posture_policy", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "get_posture_policy", "--args", '{"resource_tier":"high"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["resource_tier"] == "high"
