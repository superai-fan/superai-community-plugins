"""Tests for vendor-eval-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-vendor-eval-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: vendor-eval-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_score_rfp_matrix_ranks_and_normalizes() -> None:
    res = handle_tool("score_rfp_matrix", {
        "criteria": [
            {"name": "features", "weight": 40},
            {"name": "security", "weight": 40},
            {"name": "price", "weight": 20},
        ],
        "vendors": [
            {"name": "Alpha", "scores": {"features": 5, "security": 4, "price": 3}},
            {"name": "Beta", "scores": {"features": 3, "security": 5, "price": 5}},
        ],
        "max_score": 5,
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["leader"] == "Alpha"
    assert data["rankings"][0]["weighted_score_100"] == 84.0
    assert data["rankings"][1]["weighted_score_100"] == 84.0 or data["tie_risk"] is True


def test_check_compliance_gates_pass_and_fail() -> None:
    res = handle_tool("check_compliance_gates", {
        "vendors": [
            {
                "name": "PassCo",
                "controls": {
                    "soc2_or_iso27001": True,
                    "sso_saml_oidc": True,
                    "encryption_at_rest": True,
                    "encryption_in_transit": True,
                    "dpa_signed": True,
                    "data_export_supported": True,
                    "eu_residency": True,
                },
            },
            {
                "name": "FailCo",
                "controls": {
                    "soc2_or_iso27001": True,
                    "sso_saml_oidc": False,
                    "encryption_at_rest": True,
                    "encryption_in_transit": True,
                    "dpa_signed": False,
                    "data_export_supported": True,
                },
            },
        ],
        "preferred_controls": ["eu_residency", "private_link"],
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["passing_vendors"] == ["PassCo"]
    assert data["blocked_count"] == 1
    assert "sso_saml_oidc" in data["vendors"][1]["failed_required"]


def test_calculate_3yr_tco_with_uplift_and_npv() -> None:
    res = handle_tool("calculate_3yr_tco", {
        "option_name": "Acme",
        "annual_license": 10000,
        "annual_uplift_pct": 10.0,
        "implementation_cost": 5000,
        "annual_ops_cost": 2000,
        "discount_rate_pct": 8.0,
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["year1_cash_outflow"] == 17000.0
    assert data["yearly_breakdown"][1]["license"] == 11000.0
    assert data["yearly_breakdown"][2]["license"] == 12100.0
    assert data["total_3yr_npv"] < data["total_3yr_nominal"]


def test_compare_build_vs_buy_recommendations() -> None:
    buy_case = handle_tool("compare_build_vs_buy", {
        "build": {"eng_months": 12, "cost_per_eng_month": 15000, "annual_maintenance_cost": 50000, "time_to_value_months": 10},
        "buy": {"annual_license": 50000, "implementation_cost": 15000, "annual_ops_cost": 10000, "time_to_value_months": 2},
        "strategic_differentiator": False,
    })
    assert buy_case["ok"] is True
    assert buy_case["result"]["recommendation"] == "BUY"
    assert buy_case["result"]["delta_build_minus_buy"] > 0

    build_case = handle_tool("compare_build_vs_buy", {
        "build": {"eng_months": 4, "cost_per_eng_month": 10000, "annual_maintenance_cost": 12000, "time_to_value_months": 3},
        "buy": {"annual_license": 80000, "implementation_cost": 20000, "time_to_value_months": 1},
        "strategic_differentiator": True,
    })
    assert build_case["ok"] is True
    assert build_case["result"]["recommendation"] == "BUILD"
    assert build_case["result"]["break_even_year"] == 1


def test_render_decision_memo_overrides_blocked_leader() -> None:
    res = handle_tool("render_decision_memo", {
        "title": "Observability Platform",
        "sponsor": "VP Eng",
        "criteria": [{"name": "fit", "weight": 1}],
        "vendors": [
            {"name": "TopUncompliant", "scores": {"fit": 5}},
            {"name": "SafeChoice", "scores": {"fit": 4}},
        ],
        "compliance_vendors": [
            {"name": "TopUncompliant", "controls": {"soc2_or_iso27001": False}},
            {"name": "SafeChoice", "controls": {
                "soc2_or_iso27001": True, "sso_saml_oidc": True,
                "encryption_at_rest": True, "encryption_in_transit": True,
                "dpa_signed": True, "data_export_supported": True,
            }},
        ],
        "tco_options": [{"option_name": "SafeChoice", "annual_license": 30000}],
        "risks": ["Migration window overlaps Q4 freeze."],
    })
    assert res["ok"] is True
    assert res["result"]["recommended"] == "SafeChoice"
    assert "failed compliance gates" in res["result"]["markdown"]


def test_invalid_inputs_return_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("score_rfp_matrix", {"criteria": [], "vendors": []})["ok"] is False
    assert handle_tool("calculate_3yr_tco", {"option_name": "X", "annual_license": -5})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "calculate_3yr_tco", "--args", json.dumps({"option_name": "CLIOpt", "annual_license": 1000})]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["result"]["total_3yr_nominal"] > 3000
    assert main(["--tool", "calculate_3yr_tco", "--args", "{invalid"]) == 2
