"""Tests for llm-ops-skill."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-llm-ops-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: llm-ops-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_prompt_and_eval() -> None:
    good = handle_tool("audit_prompt_and_eval", {"prompts_versioned": True, "ci_eval_gate": True, "output_schema_validated": True, "max_score_drop_pct": 0.5, "golden_set_size": 120})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_prompt_and_eval", {"prompts_versioned": False, "ci_eval_gate": False, "max_score_drop_pct": 5.0})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_fallbacks_and_cost() -> None:
    good = handle_tool("audit_fallbacks_and_cost", {"fallback_model_configured": True, "timeout_sec": 30, "max_tokens_capped": True, "per_tenant_budget_cap": True, "daily_spend_alert": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_fallbacks_and_cost", {"timeout_sec": 0, "max_tokens_capped": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_pii_and_tracing() -> None:
    good = handle_tool("audit_pii_and_tracing", {"pii_redacted_before_trace": True, "trace_retention_days": 30, "correlation_ids_attached": True, "user_feedback_captured": True})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_pii_and_tracing", {"pii_redacted_before_trace": False, "trace_retention_days": 0})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_hallucination_monitors() -> None:
    good = handle_tool("audit_hallucination_monitors", {"groundedness_monitor": True, "refusal_rate_monitor": True, "citation_coverage_pct": 92.0, "p95_latency_sec": 2.5, "latency_sla_sec": 5.0, "alert_owner": "ai-plat"})
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_hallucination_monitors", {"p95_latency_sec": 8.0, "latency_sla_sec": 5.0, "alert_owner": ""})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_llmops_review() -> None:
    rep = handle_tool("render_llmops_review", {
        "service_name": "support-copilot",
        "prompt_eval": {"prompts_versioned": True, "ci_eval_gate": True, "output_schema_validated": True, "golden_set_size": 100},
        "fallback_cost": {"fallback_model_configured": True, "timeout_sec": 25, "max_tokens_capped": True, "per_tenant_budget_cap": True, "daily_spend_alert": True},
        "privacy_trace": {"pii_redacted_before_trace": True, "trace_retention_days": 30, "correlation_ids_attached": True, "user_feedback_captured": True},
        "hallucination": {"groundedness_monitor": True, "refusal_rate_monitor": True, "citation_coverage_pct": 95.0, "p95_latency_sec": 2.0, "latency_sla_sec": 5.0, "alert_owner": "ai-ops"},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("render_llmops_review", {})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"prompts_versioned": True, "ci_eval_gate": True, "output_schema_validated": True, "golden_set_size": 80})
    assert main(["--tool", "audit_prompt_and_eval", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "audit_prompt_and_eval", "--args", "{bad"]) == 2
