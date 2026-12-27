"""Tests for cisa-kev-triage plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-cisa-kev-triage"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/cisa-kev-triage"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_prioritize_finding_ssvc_verdicts():
    act = handle_tool("prioritize_finding", {"finding": {"cve": "CVE-2026-1", "in_kev": True, "epss": 0.9, "cvss": 9.8, "exposure": "internet", "asset_criticality": "critical"}})["result"]
    assert act["ssvc_decision"] == "act"
    assert act["sla_days"] == 3

    trk = handle_tool("prioritize_finding", {"finding": {"cve": "CVE-2026-2", "in_kev": False, "epss": 0.01, "cvss": 4.3, "exposure": "isolated", "asset_criticality": "low"}})["result"]
    assert trk["ssvc_decision"] == "track"


def test_rank_vulnerability_queue():
    findings = [
        {"cve": "CVE-LOW", "in_kev": False, "epss": 0.01, "cvss": 4.0, "exposure": "isolated", "asset_criticality": "low"},
        {"cve": "CVE-ACT", "in_kev": True, "known_ransomware": True, "epss": 0.95, "cvss": 9.8, "exposure": "internet", "asset_criticality": "high"},
    ]
    res = handle_tool("rank_vulnerability_queue", {"findings": findings})
    assert res["ok"] is True
    d = res["result"]
    assert d["queue"][0]["cve"] == "CVE-ACT"
    assert d["noise_filtered_pct"] == 50.0


def test_evaluate_kev_slas():
    findings = [
        {"cve": "CVE-1", "in_kev": True, "exposure": "internet", "detected_at": "2026-01-01", "status": "open"},
        {"cve": "CVE-2", "in_kev": True, "exposure": "internet", "detected_at": "2026-01-01", "status": "patched"},
    ]
    res = handle_tool("evaluate_kev_slas", {"findings": findings, "as_of": "2026-01-10"})
    assert res["ok"] is True
    assert res["result"]["overdue_count"] == 1
    assert res["result"]["compliant"] is False


def test_simulate_epss_cutoff():
    findings = [
        {"cve": "C1", "in_kev": True, "epss": 0.8},
        {"cve": "C2", "in_kev": False, "epss": 0.02},
        {"cve": "C3", "in_kev": False, "epss": 0.05},
    ]
    res = handle_tool("simulate_epss_cutoff", {"findings": findings, "cutoffs": [0.1, 0.5]})
    assert res["ok"] is True
    row = res["result"]["sweep"][0]
    assert row["kev_recall_without_override"] == 100.0
    assert row["queue_reduction_pct"] > 50.0


def test_get_sla_policy():
    res = handle_tool("get_sla_policy", {})
    assert res["ok"] is True
    assert res["result"]["sla_days"]["act"] == 3


def test_kev_explicit_due_date_wins_if_earlier():
    res = handle_tool(
        "evaluate_kev_slas",
        {"findings": [{"cve": "C9", "in_kev": True, "exposure": "internal", "detected_at": "2026-01-01", "kev_due_date": "2026-01-02"}], "as_of": "2026-01-05"},
    )
    assert res["result"]["items"][0]["due_date"] == "2026-01-02"
    assert res["result"]["overdue_count"] == 1


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("prioritize_finding", {"finding": "bad"})["ok"] is False
    assert handle_tool("simulate_epss_cutoff", {"findings": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "get_sla_policy", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "get_sla_policy", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["sla_days"]["track"] == 90
