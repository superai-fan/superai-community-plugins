"""Tests for ai-act-risk-map plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-ai-act-risk-map"
    assert m["execution_mode"] == "cloud_mcp"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/ai-act-risk-map"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_classify_all_four_tiers():
    p = handle_tool("classify_ai_system", {"system": {"name": "s1", "social_scoring": True}})["result"]
    assert p["risk_tier"] == "prohibited" and p["deployment_permitted"] is False

    h = handle_tool("classify_ai_system", {"system": {"name": "s2", "domain": "employment"}})["result"]
    assert h["risk_tier"] == "high_risk"

    lim = handle_tool("classify_ai_system", {"system": {"name": "s3", "flags": ["chatbot"]}})["result"]
    assert lim["risk_tier"] == "limited"

    mn = handle_tool("classify_ai_system", {"system": {"name": "s4", "domain": "spam_filter"}})["result"]
    assert mn["risk_tier"] == "minimal"


def test_get_tier_obligations_gpai():
    res = handle_tool("get_tier_obligations", {"tier": "high_risk", "is_gpai": True, "systemic_risk_gpai": True})
    assert res["ok"] is True
    assert res["result"]["count"] == 11


def test_score_conformity_limited_and_high():
    ok = handle_tool("score_conformity", {"tier": "limited", "controls": {"user_transparency_notice": True, "synthetic_content_labeling": True}})
    assert ok["result"]["compliant"] is True
    assert ok["result"]["score"] == 100.0

    bad = handle_tool("score_conformity", {"tier": "prohibited", "controls": {}})
    assert bad["result"]["compliant"] is False


def test_audit_ai_portfolio():
    res = handle_tool(
        "audit_ai_portfolio",
        {
            "systems": [
                {"name": "helper", "domain": "notes"},
                {"name": "scorer", "social_scoring": True},
                {"name": "hire", "domain": "employment", "controls": {}},
            ]
        },
    )
    assert res["ok"] is True
    assert res["result"]["prohibited_count"] == 1
    assert res["result"]["compliant_count"] == 1


def test_generate_governance_plan():
    res = handle_tool("generate_governance_plan", {"system": {"name": "credit", "domain": "credit_scoring"}, "controls": {"human_oversight": True}})
    assert res["ok"] is True
    assert res["result"]["risk_tier"] == "high_risk"
    assert res["result"]["action_count"] == 8


def test_minimal_conformity_is_full():
    res = handle_tool("score_conformity", {"tier": "minimal", "controls": {}})
    assert res["result"]["score"] == 100.0
    assert res["result"]["compliant"] is True


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("get_tier_obligations", {"tier": "invalid"})["ok"] is False
    assert handle_tool("audit_ai_portfolio", {"systems": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "classify_ai_system", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "classify_ai_system", "--args", '{"system":{"name":"bot","flags":["chatbot"]}}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["risk_tier"] == "limited"
