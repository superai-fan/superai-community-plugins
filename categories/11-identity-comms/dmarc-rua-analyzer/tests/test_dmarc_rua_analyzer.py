"""Tests for dmarc-rua-analyzer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dmarc_rua_analyzer as mod

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feedback>
  <report_metadata>
    <org_name>example.test</org_name>
    <email>dmarc@example.test</email>
    <report_id>rpt-2026-001</report_id>
    <date_range><begin>1735100000</begin><end>1735186400</end></date_range>
  </report_metadata>
  <policy_published>
    <domain>example.com</domain>
    <adkim>r</adkim>
    <aspf>r</aspf>
    <p>none</p>
    <sp>none</sp>
    <pct>100</pct>
  </policy_published>
  <record>
    <row>
      <source_ip>192.0.2.10</source_ip>
      <count>120</count>
      <policy_evaluated><disposition>none</disposition><dkim>pass</dkim><spf>pass</spf></policy_evaluated>
    </row>
    <identifiers><header_from>example.com</header_from></identifiers>
    <auth_results>
      <dkim><domain>example.com</domain><selector>s1</selector><result>pass</result></dkim>
      <spf><domain>example.com</domain><scope>mfrom</scope><result>pass</result></spf>
    </auth_results>
  </record>
  <record>
    <row>
      <source_ip>198.51.100.25</source_ip>
      <count>30</count>
      <policy_evaluated><disposition>none</disposition><dkim>pass</dkim><spf>fail</spf></policy_evaluated>
    </row>
    <identifiers><header_from>example.com</header_from></identifiers>
  </record>
  <record>
    <row>
      <source_ip>203.0.113.77</source_ip>
      <count>10</count>
      <policy_evaluated><disposition>quarantine</disposition><dkim>fail</dkim><spf>fail</spf></policy_evaluated>
    </row>
    <identifiers><header_from>other.test</header_from></identifiers>
  </record>
</feedback>
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dmarc-rua-analyzer"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_rua_xml_structure() -> None:
    res = mod.parse_rua_xml(SAMPLE_XML)
    assert res["report_metadata"]["report_id"] == "rpt-2026-001"
    assert res["policy_published"]["domain"] == "example.com"
    assert res["record_count"] == 3
    assert res["total_messages"] == 160


def test_rejects_dtd_and_wrong_root() -> None:
    dtd_xml = "<!DOCTYPE feedback [<!ENTITY x 'y'>]><feedback/>"
    assert mod.handle_tool("parse_rua_xml", {"xml_content": dtd_xml})["ok"] is False
    assert mod.handle_tool("parse_rua_xml", {"xml_content": "<other/>"})["ok"] is False


def test_summarize_alignment_breakdown() -> None:
    res = mod.summarize_alignment(SAMPLE_XML)
    assert res["total_messages"] == 160
    assert res["dmarc_passed"] == 150
    assert res["dmarc_failed"] == 10
    assert res["alignment_breakdown"]["both_pass"] == 120
    assert res["alignment_breakdown"]["dkim_only_pass"] == 30
    assert res["dispositions"]["quarantine"] == 10


def test_rank_sending_sources_classification() -> None:
    res = mod.rank_sending_sources(SAMPLE_XML, top_n=5)
    assert res["unique_sources"] == 3
    by_ip = {s["source_ip"]: s for s in res["top_sources"]}
    assert by_ip["192.0.2.10"]["classification"] == "legitimate"
    assert by_ip["203.0.113.77"]["classification"] == "suspicious_spoof"


def test_detect_spoofing_anomalies() -> None:
    res = mod.detect_spoofing_anomalies(SAMPLE_XML, fail_rate_threshold=0.5, min_volume=5)
    assert res["has_high_risk"] is True
    codes = {a["code"] for a in res["anomalies"]}
    assert "HIGH_FAILURE_SOURCE" in codes
    assert "HEADER_FROM_MISMATCH" in codes
    assert "ENFORCED_DISPOSITION" in codes


def test_assess_reject_readiness_quarantine_and_reject() -> None:
    q = mod.assess_reject_readiness(SAMPLE_XML, min_pass_rate=98.0, min_messages=100)
    assert q["verdict"] == "ready_for_quarantine"
    assert q["recommended_policy"] == "quarantine"

    clean_xml = (
        "<feedback><policy_published><domain>example.com</domain><p>none</p></policy_published>"
        "<record><row><source_ip>192.0.2.5</source_ip><count>200</count>"
        "<policy_evaluated><disposition>none</disposition><dkim>pass</dkim><spf>pass</spf></policy_evaluated>"
        "</row><identifiers><header_from>example.com</header_from></identifiers></record></feedback>"
    )
    r = mod.assess_reject_readiness(clean_xml, min_pass_rate=98.0, min_messages=100)
    assert r["verdict"] == "ready_for_reject"
    assert r["recommended_policy"] == "reject"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("rank_sending_sources", {"xml_content": SAMPLE_XML, "top_n": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "summarize_alignment", "--args", json.dumps({"xml_content": SAMPLE_XML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["dmarc_passed"] == 150
