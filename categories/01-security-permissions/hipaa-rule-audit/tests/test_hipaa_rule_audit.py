"""Tests for hipaa-rule-audit plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-hipaa-rule-audit"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/hipaa-rule-audit"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_safeguards():
    res = handle_tool("list_safeguards", {"family": "technical", "spec": "required"})
    assert res["ok"] is True
    assert res["result"]["count"] == 3


def test_evaluate_safeguards_addressable_justification():
    res = handle_tool(
        "evaluate_safeguards",
        {
            "families": ["physical"],
            "statuses": [
                {"id": "164.310(a)(1)", "implemented": False, "justification": "Cloud-only SaaS with no owned data center."},
                {"id": "164.310(c)", "implemented": True},
                {"id": "164.310(d)(1)", "implemented": True},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["compliant"] is True
    assert res["result"]["counts"]["equivalent_justified"] == 1


def test_audit_baa_checklist():
    bad = handle_tool("audit_baa_checklist", {"vendors": [{"name": "mail", "handles_ephi": True, "signed": False, "clauses": ["safeguards"]}]})
    assert bad["result"]["compliant"] is False
    assert bad["result"]["finding_count"] == 2

    ok = handle_tool(
        "audit_baa_checklist",
        {"vendors": [{"name": "db", "handles_ephi": True, "signed": True, "clauses": ["permitted_uses", "safeguards", "breach_notice", "subcontractor_flowdown", "termination_return"]}]},
    )
    assert ok["result"]["compliant"] is True


def test_check_breach_notice_thresholds():
    large = handle_tool("check_breach_notice", {"discovered_at": "2026-01-01", "individuals_affected": 750, "as_of": "2026-03-10"})
    assert large["result"]["reportable_breach"] is True
    assert large["result"]["immediate_regulator_notice"] is True
    assert large["result"]["media_notice_required"] is True
    assert large["result"]["overdue"] is True

    enc = handle_tool("check_breach_notice", {"discovered_at": "2026-01-01", "individuals_affected": 1000, "encrypted_safe_harbor": True})
    assert enc["result"]["reportable_breach"] is False


def test_generate_gap_plan():
    res = handle_tool("generate_gap_plan", {"families": ["technical"], "statuses": []})
    assert res["ok"] is True
    assert res["result"]["gap_count"] == 6
    assert res["result"]["plan"][0]["spec"] == "required"


def test_baa_skips_non_ephi_vendor():
    res = handle_tool("audit_baa_checklist", {"vendors": [{"name": "blog-cdn", "handles_ephi": False, "signed": False}]})
    assert res["result"]["ephi_vendor_count"] == 0
    assert res["result"]["compliant"] is True


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_safeguards", {"family": "invalid"})["ok"] is False
    assert handle_tool("check_breach_notice", {"discovered_at": "bad", "individuals_affected": 1})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_safeguards", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_safeguards", "--args", '{"family":"physical"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 3
