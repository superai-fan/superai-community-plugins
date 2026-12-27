"""Tests for ai-eval-design-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ai_eval_design_kit as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def _good_plan() -> dict:
    return {
        "golden_dataset": {
            "size": 250,
            "labeled_by_domain_experts": True,
            "has_edge_cases": True,
            "has_adversarial_cases": True,
            "train_overlap_checked": True,
            "last_updated_days_ago": 15,
        },
        "offline_metrics": ["recall@5", "faithfulness"],
        "online_guardrails": ["latency_p95", "thumbs_down_rate"],
        "human_eval_rubric": "5-point groundedness and helpfulness scale",
        "latency_p95_ceiling_ms": 1800,
        "cost_per_1k_ceiling_usd": 1.2,
        "rollback_trigger": "thumbs_down_rate > 5%",
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ai-eval-design-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: ai-eval-design-kit" in skill
    assert "golden dataset" in skill.lower() and "rubric" in skill.lower()


def test_audit_golden_dataset() -> None:
    ok = mod.audit_golden_dataset(_good_plan()["golden_dataset"])
    assert ok["score"] == 100
    assert ok["grade"] == "A"

    bad = mod.audit_golden_dataset({"size": 10, "last_updated_days_ago": 180})
    assert bad["score"] < 40
    assert "dataset_too_small_under_50" in bad["issues"]


def test_audit_eval_plan() -> None:
    ok = mod.audit_eval_plan(_good_plan())
    assert ok["ready_to_eval"] is True
    assert ok["score"] == 100

    inc = mod.audit_eval_plan({})
    assert inc["ready_to_eval"] is False
    assert len(inc["missing_pillars"]) == 5


def test_evaluate_launch_gate_verdicts() -> None:
    go = mod.evaluate_launch_gate({
        "quality_score": 0.91,
        "hallucination_rate_pct": 1.0,
        "safety_pass_rate_pct": 99.6,
        "latency_p95_ms": 1400,
        "cost_per_1k_usd": 0.8,
    })
    assert go["decision"] == "go"

    cond = mod.evaluate_launch_gate({"quality_score": 0.9, "safety_pass_rate_pct": 99.5, "latency_p95_ms": 3200})
    assert cond["decision"] == "conditional_go"

    nogo = mod.evaluate_launch_gate({"quality_score": 0.6, "hallucination_rate_pct": 8.0})
    assert nogo["decision"] == "no_go"


def test_build_eval_checklist() -> None:
    rag = mod.build_eval_checklist("rag")
    assert any("Recall@K" in i for i in rag["checklist"])


def test_render_eval_plan_md_envelope() -> None:
    out = mod.handle_tool(
        "render_eval_plan_md",
        {
            "feature": "Support Copilot",
            "task_type": "rag",
            "plan": _good_plan(),
            "metrics": {"quality_score": 0.92, "hallucination_rate_pct": 1.1, "safety_pass_rate_pct": 99.8},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_eval_plan_md"
    assert "# AI Evaluation Plan: `Support Copilot` (`rag`)" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_eval_checklist", {"task_type": "magic"})["ok"] is False
    assert mod.handle_tool("render_eval_plan_md", {"feature": "", "plan": {}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_eval_checklist", "--args", json.dumps({"task_type": "agent"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["task_type"] == "agent"
