"""Tests for pci-dss-scope-map plugin."""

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

ASSETS = [
    {"id": "pay-vault", "stores_chd": True},
    {"id": "checkout", "stores_chd": False},
    {"id": "analytics", "stores_chd": False},
    {"id": "idp", "security_impacting": True},
    {"id": "blog", "stores_chd": False},
]

FLOWS = [
    {"source": "checkout", "target": "pay-vault", "encrypted": True},
    {"source": "analytics", "target": "checkout", "encrypted": False},
]


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-pci-dss-scope-map"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/pci-dss-scope-map"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_classify_cde_scope():
    res = handle_tool("classify_cde_scope", {"assets": ASSETS, "flows": FLOWS})
    assert res["ok"] is True
    z = res["result"]["classifications"]
    assert z["pay-vault"] == "cde"
    assert z["checkout"] == "connected_to"
    assert z["analytics"] == "connected_to"
    assert z["idp"] == "security_impacting"
    assert z["blog"] == "out_of_scope"


def test_audit_segmentation_flows():
    flows = [{"source": "checkout", "target": "pay-vault", "encrypted": False, "firewall_enforced": False, "port": "*"}]
    res = handle_tool("audit_segmentation_flows", {"assets": ASSETS, "flows": flows})
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    codes = {f["code"] for f in res["result"]["findings"]}
    assert {"UNENCRYPTED_CDE_FLOW", "UNSEGMENTED_BOUNDARY", "WILDCARD_PORT_CDE"} <= codes


def test_validate_compensating_control():
    good = handle_tool(
        "validate_compensating_control",
        {
            "control": {
                "id": "REQ-3.5",
                "constraint": "Legacy ERP cannot support native HSM APIs.",
                "objective": "Protect stored cardholder PAN from unauthorized read.",
                "definition": "Apply column-level envelope encryption with isolated KMS.",
                "risk_addressed": "Offline database dump or insider read exposure.",
                "maintenance_plan": "Quarterly key rotation and access log review.",
                "assessor_validated": True,
            }
        },
    )
    assert good["result"]["valid"] is True

    bad = handle_tool("validate_compensating_control", {"control": {"id": "REQ-1"}})
    assert bad["result"]["valid"] is False
    assert len(bad["result"]["missing_fields"]) == 5


def test_assess_saq_readiness():
    a = handle_tool("assess_saq_readiness", {"stores_chd": False, "uses_redirect_iframe_only": True, "controls": {"tls_1_2_plus": True, "mfa_admin": True, "segmentation_tested": True, "waf_enabled": True, "quarterly_asv_scan": True, "immutable_audit_logs": True}})
    assert a["result"]["recommended_saq"] == "SAQ-A"
    assert a["result"]["ready"] is True

    d = handle_tool("assess_saq_readiness", {"stores_chd": True, "controls": {}})
    assert d["result"]["recommended_saq"] == "SAQ-D"
    assert d["result"]["ready"] is False


def test_suggest_scope_reduction():
    res = handle_tool("suggest_scope_reduction", {"assets": ASSETS, "flows": FLOWS})
    assert res["ok"] is True
    sug = res["result"]["suggestions"]
    assert sug[0]["assets_removed_from_scope"] == 2


def test_tokenized_boundary_isolates_cde():
    flows = [{"source": "checkout", "target": "pay-vault", "tokenized_boundary": True, "encrypted": True}]
    res = handle_tool("classify_cde_scope", {"assets": ASSETS, "flows": flows})
    assert res["result"]["classifications"]["checkout"] == "out_of_scope"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("classify_cde_scope", {"assets": "bad", "flows": []})["ok"] is False
    assert handle_tool("validate_compensating_control", {"control": "bad"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "assess_saq_readiness", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "assess_saq_readiness", "--args", '{"stores_chd":false,"uses_redirect_iframe_only":true}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["recommended_saq"] == "SAQ-A"
