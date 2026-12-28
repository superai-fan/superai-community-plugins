"""Tests for pam-priv-auditor plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-pam-priv-auditor"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/pam-priv-auditor"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_audit_standing_admins():
    res = handle_tool(
        "audit_standing_admins",
        {
            "accounts": [
                {"id": "svc-1", "standing": True, "shared": True, "mfa": False, "days_since_login": 120},
                {"id": "jit-1", "standing": False, "shared": False, "mfa": True, "days_since_login": 3},
            ]
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["standing_admin_count"] == 1
    assert d["compliant"] is False
    assert d["finding_count"] == 4


def test_audit_jit_elevations():
    ok = handle_tool(
        "audit_jit_elevations",
        {"elevations": [{"id": "e1", "requester": "alice", "approver": "bob", "ticket": "SEC-101", "ttl_minutes": 60}]},
    )
    assert ok["result"]["compliant"] is True

    bad = handle_tool(
        "audit_jit_elevations",
        {"elevations": [{"id": "e2", "requester": "alice", "approver": "alice", "ticket": "none", "ttl_minutes": 480}]},
    )
    assert bad["result"]["compliant"] is False
    assert bad["result"]["finding_count"] == 3


def test_audit_break_glass():
    bad = handle_tool(
        "audit_break_glass",
        {"sessions": [{"id": "b1", "approvers": ["ops1"], "session_recorded": False, "alert_sent": False, "post_incident_review": False, "duration_minutes": 90}]},
    )
    assert bad["result"]["compliant"] is False
    assert bad["result"]["finding_count"] == 5

    ok = handle_tool(
        "audit_break_glass",
        {"sessions": [{"id": "b2", "approvers": ["ops1", "sec1"], "session_recorded": True, "alert_sent": True, "post_incident_review": True, "duration_minutes": 30}]},
    )
    assert ok["result"]["compliant"] is True


def test_detect_approval_anomalies():
    elevs = [
        {"id": "e1", "requester": "a", "approver": "b", "timestamp": "2026-01-05T10:00:00Z"},
        {"id": "e2", "requester": "a", "approver": "b", "timestamp": "2026-01-05T11:00:00Z"},
        {"id": "e3", "requester": "a", "approver": "b", "timestamp": "2026-01-05T23:30:00Z"},
        {"id": "e4", "requester": "c", "approver": "c", "timestamp": "2026-01-05T09:00:00Z"},
    ]
    res = handle_tool("detect_approval_anomalies", {"elevations": elevs})
    assert res["ok"] is True
    d = res["result"]
    assert d["anomaly_detected"] is True
    assert d["self_approval_ids"] == ["e4"]
    assert d["off_hours_ids"] == ["e3"]
    assert len(d["concentrated_approvers"]) == 1


def test_score_pam_posture_good_and_bad():
    good = handle_tool(
        "score_pam_posture",
        {
            "accounts": [{"id": "u1", "standing": False, "mfa": True}],
            "elevations": [{"id": "e1", "requester": "u1", "approver": "u2", "ticket": "SEC-7", "ttl_minutes": 30}],
            "sessions": [{"id": "b1", "approvers": ["u2", "u3"], "session_recorded": True, "alert_sent": True, "post_incident_review": True, "duration_minutes": 20}],
        },
    )
    assert good["result"]["score"] == 100
    assert good["result"]["grade"] == "A"

    bad = handle_tool(
        "score_pam_posture",
        {"accounts": [{"id": "u1", "standing": True, "shared": True, "mfa": False}]},
    )
    assert bad["result"]["score"] < 50


def test_audit_standing_admins_clean_list():
    res = handle_tool("audit_standing_admins", {"accounts": []})
    assert res["ok"] is True
    assert res["result"]["compliant"] is True


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_standing_admins", {"accounts": "bad"})["ok"] is False
    assert handle_tool("audit_break_glass", {"sessions": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "score_pam_posture", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "score_pam_posture", "--args", '{"accounts":[]}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["score"] == 100
