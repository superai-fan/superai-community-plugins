"""Tests for ccpa-cpra-mapper plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-ccpa-cpra-mapper"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/ccpa-cpra-mapper"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_evaluate_gpc_handling():
    ok = handle_tool("evaluate_gpc_handling", {"sec_gpc": "1", "tags_fired": ["core_analytics"], "sale_share_enabled": False, "user_acknowledged": True})
    assert ok["result"]["compliant"] is True

    bad = handle_tool("evaluate_gpc_handling", {"sec_gpc": "1", "tags_fired": ["ad_retargeting"], "sale_share_enabled": True})
    assert bad["result"]["compliant"] is False
    assert bad["result"]["leaked_tags"] == ["ad_retargeting"]


def test_audit_notice_at_collection():
    ok = handle_tool(
        "audit_notice_at_collection",
        {
            "notice": {
                "categories_collected": ["identifiers"],
                "business_purposes": ["service_delivery"],
                "retention_periods": {"identifiers": "24m"},
                "sells_or_shares": False,
                "opt_out_url": "https://example.org/privacy/opt-out",
            }
        },
    )
    assert ok["result"]["compliant"] is True

    bad = handle_tool("audit_notice_at_collection", {"notice": {"sells_or_shares": True, "collects_spi": True}})
    assert bad["result"]["compliant"] is False
    assert len(bad["result"]["missing_fields"]) >= 3


def test_check_spi_controls():
    res = handle_tool(
        "check_spi_controls",
        {"data_elements": [{"name": "loc", "category": "precise_geolocation", "purpose_limited": False, "used_for_ads": True, "encrypted": False}]},
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    assert res["result"]["finding_count"] == 3


def test_audit_vendor_contracts():
    full = ["no_selling_or_sharing", "purpose_limitation", "no_cross_combine", "compliance_notice", "audit_right"]
    ok = handle_tool("audit_vendor_contracts", {"vendors": [{"name": "v1", "clauses": full}]})
    assert ok["result"]["compliant"] is True

    bad = handle_tool("audit_vendor_contracts", {"vendors": [{"name": "v2", "clauses": ["purpose_limitation"]}]})
    assert bad["result"]["compliant"] is False


def test_score_cpra_readiness():
    all_on = {k: True for k in ("notice_at_collection", "gpc_honored", "opt_out_link", "spi_limit_link", "dsr_workflow", "vendor_addenda", "retention_schedule", "annual_risk_assessment")}
    res = handle_tool("score_cpra_readiness", {"controls": all_on})
    assert res["result"]["score"] == 100.0
    assert res["result"]["ready"] is True


def test_gpc_inactive_allows_normal_tags():
    res = handle_tool("evaluate_gpc_handling", {"sec_gpc": "0", "tags_fired": ["ad_retargeting"], "sale_share_enabled": True})
    assert res["result"]["compliant"] is True
    assert res["result"]["gpc_active"] is False


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_notice_at_collection", {"notice": "bad"})["ok"] is False
    assert handle_tool("score_cpra_readiness", {"controls": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "score_cpra_readiness", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "score_cpra_readiness", "--args", '{"controls":{"gpc_honored":true}}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["score"] == 20.0
