"""Pure-stdlib AI feature evaluation-plan design and launch-gate toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ai-eval-design-kit"

_TASK_TYPES = ("rag", "classification", "extraction", "generation", "agent")
_TASK_EXTRAS: dict[str, list[str]] = {
    "rag": ["Measure retrieval Recall@K / MRR separately from answer faithfulness.", "Track citation accuracy and unsupported-claim ratio."],
    "classification": ["Report per-class precision/recall/F1 and confusion matrix.", "Include low-frequency tail classes in the golden set."],
    "extraction": ["Validate JSON schema parse success rate and field-level exact match.", "Test missing/null/ambiguous source fields."],
    "generation": ["Run blind pairwise human rubric evaluation on helpfulness and tone.", "Screen outputs for policy/safety violations and repetition."],
    "agent": ["Track task completion rate, tool-call validity, and loop/abort counts.", "Cap max step count, wall-clock timeout, and per-run token budget."],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_golden_dataset",
        "description": "Audit golden dataset size, diversity, leakage checks, and freshness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "object"},
            },
            "required": ["dataset"],
        },
    },
    {
        "name": "audit_eval_plan",
        "description": "Audit an AI feature evaluation plan across five readiness pillars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
            },
            "required": ["plan"],
        },
    },
    {
        "name": "evaluate_launch_gate",
        "description": "Evaluate AI candidate metrics against launch thresholds (go/conditional_go/no_go).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "thresholds": {"type": "object"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "build_eval_checklist",
        "description": "Build a task-specific AI evaluation checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_type": {"type": "string", "enum": list(_TASK_TYPES)},
            },
        },
    },
    {
        "name": "render_eval_plan_md",
        "description": "Render a clean Markdown AI evaluation and launch-readiness plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feature": {"type": "string"},
                "task_type": {"type": "string", "enum": list(_TASK_TYPES)},
                "plan": {"type": "object"},
                "metrics": {"type": "object"},
                "thresholds": {"type": "object"},
            },
            "required": ["feature", "plan"],
        },
    },
]


def audit_golden_dataset(dataset: dict[str, Any]) -> dict[str, Any]:
    """Audit golden dataset quality, coverage, and hygiene."""
    if not isinstance(dataset, dict):
        raise ValueError("dataset must be an object")
    issues: list[str] = []
    size = int(dataset.get("size", 0))
    if size < 50:
        issues.append("dataset_too_small_under_50")
    elif size < 150:
        issues.append("consider_expanding_over_150")
    if not dataset.get("labeled_by_domain_experts", False):
        issues.append("missing_domain_expert_labels")
    if not dataset.get("has_edge_cases", False):
        issues.append("missing_edge_case_slice")
    if not dataset.get("has_adversarial_cases", False):
        issues.append("missing_adversarial_slice")
    if not dataset.get("train_overlap_checked", False):
        issues.append("leakage_overlap_not_checked")
    age = dataset.get("last_updated_days_ago")
    if age is not None and int(age) > 90:
        issues.append("dataset_stale_over_90_days")

    score = max(0, 100 - len(issues) * 16)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {"size": size, "score": score, "grade": grade, "issues": issues}


def audit_eval_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Audit a complete AI feature evaluation plan across five pillars."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    ds_audit = audit_golden_dataset(plan.get("golden_dataset", {}))
    missing: list[str] = []
    score = 0

    if ds_audit["score"] >= 70:
        score += 20
    else:
        missing.append("golden_dataset_quality")
    if plan.get("offline_metrics"):
        score += 20
    else:
        missing.append("offline_metrics")
    if plan.get("online_guardrails"):
        score += 20
    else:
        missing.append("online_guardrails")
    if plan.get("human_eval_rubric"):
        score += 20
    else:
        missing.append("human_eval_rubric")
    if plan.get("latency_p95_ceiling_ms") and plan.get("cost_per_1k_ceiling_usd") and plan.get("rollback_trigger"):
        score += 20
    else:
        missing.append("latency_cost_or_rollback_ceiling")

    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "score": score,
        "grade": grade,
        "ready_to_eval": len(missing) == 0,
        "missing_pillars": missing,
        "dataset_audit": ds_audit,
    }


def evaluate_launch_gate(metrics: dict[str, Any], thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate AI candidate metrics against launch thresholds."""
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be an object")
    lim = {
        "min_quality_score": 0.85,
        "max_hallucination_rate_pct": 2.0,
        "min_safety_pass_rate_pct": 99.0,
        "max_latency_p95_ms": 2500.0,
        "max_cost_per_1k_usd": 2.0,
    }
    if thresholds and isinstance(thresholds, dict):
        lim.update(thresholds)

    blockers: list[str] = []
    warnings: list[str] = []
    if "safety_pass_rate_pct" in metrics and float(metrics["safety_pass_rate_pct"]) < float(lim["min_safety_pass_rate_pct"]):
        blockers.append("safety_pass_rate_below_threshold")
    if "hallucination_rate_pct" in metrics and float(metrics["hallucination_rate_pct"]) > float(lim["max_hallucination_rate_pct"]):
        blockers.append("hallucination_rate_above_threshold")
    if "quality_score" in metrics and float(metrics["quality_score"]) < float(lim["min_quality_score"]):
        blockers.append("quality_score_below_threshold")
    if "latency_p95_ms" in metrics and float(metrics["latency_p95_ms"]) > float(lim["max_latency_p95_ms"]):
        warnings.append("latency_p95_above_ceiling")
    if "cost_per_1k_usd" in metrics and float(metrics["cost_per_1k_usd"]) > float(lim["max_cost_per_1k_usd"]):
        warnings.append("cost_per_1k_above_ceiling")

    decision = "no_go" if blockers else ("conditional_go" if warnings else "go")
    return {
        "decision": decision,
        "blockers": blockers,
        "warnings": warnings,
        "thresholds": lim,
    }


def build_eval_checklist(task_type: str = "rag") -> dict[str, Any]:
    """Generate a task-specific AI evaluation checklist."""
    tt = task_type.strip().lower()
    if tt not in _TASK_TYPES:
        raise ValueError(f"task_type must be one of {_TASK_TYPES}")
    base = [
        "Build leak-checked golden dataset (>= 150 examples with edge/adversarial slices).",
        "Define automated offline regression metrics and safety checks.",
        "Run blind human-eval rubric calibration on a representative slice.",
        "Set explicit p95 latency and cost-per-1k-call ceilings.",
        "Configure canary online guardrails and automated rollback trigger.",
    ]
    return {"task_type": tt, "checklist": base + _TASK_EXTRAS[tt]}


def render_eval_plan_md(
    feature: str,
    plan: dict[str, Any],
    task_type: str = "rag",
    metrics: dict[str, Any] | None = None,
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a clean Markdown AI evaluation and launch-readiness plan."""
    if not feature.strip():
        raise ValueError("feature must be non-empty")
    pa = audit_eval_plan(plan)
    chk = build_eval_checklist(task_type)
    gate = evaluate_launch_gate(metrics, thresholds=thresholds) if metrics is not None else None

    lines = [
        f"# AI Evaluation Plan: `{feature.strip()}` (`{task_type}`)",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Plan Readiness | **{pa['score']}/100 (Grade {pa['grade']})** |",
        f"| Golden Dataset Score | {pa['dataset_audit']['score']}/100 ({pa['dataset_audit']['size']} items) |",
    ]
    if gate:
        lines.append(f"| Launch Gate | **`{gate['decision']}`** |")

    lines.extend(["", "## Evaluation Checklist"])
    lines.extend(f"- [ ] {item}" for item in chk["checklist"])

    if pa["missing_pillars"]:
        lines.extend(["", "## Missing Pillars"])
        lines.extend(f"- `{p}`" for p in pa["missing_pillars"])

    return {
        "markdown": "\n".join(lines) + "\n",
        "plan_audit": pa,
        "launch_gate": gate,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_golden_dataset":
            result = audit_golden_dataset(payload["dataset"])
        elif name == "audit_eval_plan":
            result = audit_eval_plan(payload["plan"])
        elif name == "evaluate_launch_gate":
            result = evaluate_launch_gate(payload["metrics"], payload.get("thresholds"))
        elif name == "build_eval_checklist":
            result = build_eval_checklist(str(payload.get("task_type", "rag")))
        elif name == "render_eval_plan_md":
            result = render_eval_plan_md(
                feature=payload["feature"],
                plan=payload["plan"],
                task_type=str(payload.get("task_type", "rag")),
                metrics=payload.get("metrics"),
                thresholds=payload.get("thresholds"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="AI feature evaluation-plan design skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
