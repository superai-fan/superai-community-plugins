"""Tests for dora-ict-mapper plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-dora-ict-mapper"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/dora-ict-mapper"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_dora_controls():
    res = handle_tool("list_dora_controls", {"pillar": "risk_management"})
    assert res["ok"] is True
    assert res["result"]["count"] == 3


def test_evaluate_dora_posture():
    all_ids = [c["id"] for c in handle_tool("list_dora_controls", {})["result"]["controls"]]
    full = handle_tool("evaluate_dora_posture", {"implemented_ids": all_ids})
    assert full["result"]["overall_score"] == 100.0
    assert full["result"]["ready"] is True

    partial = handle_tool("evaluate_dora_posture", {"implemented_ids": ["DORA-RM-1"]})
    assert partial["result"]["ready"] is False
    assert partial["result"]["missing_count"] == 9


def test_check_incident_timeline():
    overdue = handle_tool("check_incident_timeline", {"classified_at": "2026-03-01T08:00:00Z", "as_of": "2026-03-01T14:00:00Z"})
    assert overdue["result"]["sla_compliant"] is False
    assert "initial_notification_overdue" in overdue["result"]["breaches"]

    ok = handle_tool("check_incident_timeline", {"classified_at": "2026-03-01T08:00:00Z", "as_of": "2026-03-01T10:00:00Z"})
    assert ok["result"]["sla_compliant"] is True


def test_analyze_concentration_risk():
    res = handle_tool(
        "analyze_concentration_risk",
        {
            "functions": [
                {"function": "ledger", "critical": True, "provider": "cloud-a", "spend_share": 0.7, "has_exit_plan": False},
                {"function": "edge", "critical": False, "provider": "cloud-b", "spend_share": 0.3},
            ]
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["concentration_level"] == "high"
    assert d["concentrated_providers"] == ["cloud-a"]
    assert d["critical_without_exit_plan"] == ["ledger"]


def test_audit_testing_schedule():
    res = handle_tool(
        "audit_testing_schedule",
        {
            "as_of_year": 2026,
            "services": [
                {"name": "core", "critical": True, "last_basic_test_year": 2024, "last_tlpt_year": 2021},
                {"name": "docs", "critical": False, "last_basic_test_year": 2026},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    assert res["result"]["finding_count"] == 2


def test_incident_all_sent_compliant():
    res = handle_tool(
        "check_incident_timeline",
        {"classified_at": "2026-01-01T00:00:00Z", "as_of": "2026-04-01T00:00:00Z", "initial_sent": True, "intermediate_sent": True, "final_sent": True},
    )
    assert res["result"]["sla_compliant"] is True


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_dora_controls", {"pillar": "bogus"})["ok"] is False
    assert handle_tool("analyze_concentration_risk", {"functions": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_dora_controls", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_dora_controls", "--args", '{"pillar":"incident_reporting"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 2
