"""LLM evaluation regression gatekeeper comparing baseline vs candidate runs across metrics and slices."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-ci-gatekeeper"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "run_release_gate",
        "description": "Compare baseline and candidate eval metrics against release gate rules and return pass/warn/block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
                "rules": {"type": "array", "items": {"type": "object"}},
                "baseline_slices": {"type": "object"},
                "candidate_slices": {"type": "object"},
            },
            "required": ["baseline", "candidate", "rules"],
        },
    },
    {
        "name": "compare_slices",
        "description": "Compute per-slice metric deltas between baseline and candidate eval runs to spot hidden regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_slices": {"type": "object"},
                "candidate_slices": {"type": "object"},
                "regression_threshold": {"type": "number", "default": 0.03},
            },
            "required": ["baseline_slices", "candidate_slices"],
        },
    },
    {
        "name": "validate_gate_policy",
        "description": "Validate declarative release-gate rules for directions, tolerances, and severities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "render_ci_report_md",
        "description": "Render a concise Markdown CI report from a run_release_gate result.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gate_result": {"type": "object"},
                "title": {"type": "string", "default": "LLM Eval Release Gate"},
            },
            "required": ["gate_result"],
        },
    },
]


def validate_gate_policy(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate declarative CI release-gate rules."""
    if not isinstance(rules, list) or not rules:
        raise ValueError("rules must be a non-empty list")
    issues = []
    seen = set()
    for idx, rule in enumerate(rules):
        metric = str(rule.get("metric", "")).strip()
        if not metric:
            issues.append({"severity": "error", "code": "MISSING_METRIC", "message": f"Rule {idx} omits 'metric'."})
            continue
        if metric in seen:
            issues.append({"severity": "warning", "code": "DUPLICATE_METRIC_RULE", "message": f"Duplicate rule for '{metric}'."})
        seen.add(metric)
        direction = str(rule.get("direction", "higher_is_better"))
        if direction not in {"higher_is_better", "lower_is_better"}:
            issues.append({"severity": "error", "code": "INVALID_DIRECTION", "message": f"Invalid direction '{direction}' for '{metric}'."})
        sev = str(rule.get("severity", "block"))
        if sev not in {"block", "warn"}:
            issues.append({"severity": "error", "code": "INVALID_SEVERITY", "message": f"Invalid severity '{sev}' for '{metric}'."})
        if "max_drop" in rule and float(rule["max_drop"]) < 0:
            issues.append({"severity": "error", "code": "NEGATIVE_TOLERANCE", "message": f"max_drop must be non-negative for '{metric}'."})
        if "max_increase" in rule and float(rule["max_increase"]) < 0:
            issues.append({"severity": "error", "code": "NEGATIVE_TOLERANCE", "message": f"max_increase must be non-negative for '{metric}'."})

    errs = sum(1 for i in issues if i["severity"] == "error")
    return {"plugin_id": PLUGIN_ID, "rule_count": len(rules), "valid": errs == 0, "error_count": errs, "issues": issues}


def compare_slices(
    baseline_slices: dict[str, dict[str, float]],
    candidate_slices: dict[str, dict[str, float]],
    regression_threshold: float = 0.03,
) -> dict[str, Any]:
    """Compare per-slice metric deltas between baseline and candidate runs."""
    if not isinstance(baseline_slices, dict) or not isinstance(candidate_slices, dict):
        raise ValueError("baseline_slices and candidate_slices must be objects")
    shared = sorted(set(baseline_slices.keys()) & set(candidate_slices.keys()))
    rows = []
    regressed_slices = []

    for sname in shared:
        bs = baseline_slices[sname]
        cs = candidate_slices[sname]
        deltas = {}
        slice_regressed = False
        for metric in sorted(set(bs.keys()) & set(cs.keys())):
            delta = round(float(cs[metric]) - float(bs[metric]), 4)
            deltas[metric] = {"baseline": float(bs[metric]), "candidate": float(cs[metric]), "delta": delta}
            if delta < -regression_threshold:
                slice_regressed = True
        if slice_regressed:
            regressed_slices.append(sname)
        rows.append({"slice": sname, "regressed": slice_regressed, "metrics": deltas})

    return {
        "plugin_id": PLUGIN_ID,
        "shared_slice_count": len(shared),
        "regressed_slice_count": len(regressed_slices),
        "regressed_slices": regressed_slices,
        "slices": rows,
    }


def run_release_gate(
    baseline: dict[str, float],
    candidate: dict[str, float],
    rules: list[dict[str, Any]],
    baseline_slices: dict[str, dict[str, float]] | None = None,
    candidate_slices: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Execute release gate checks comparing baseline vs candidate runs."""
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise ValueError("baseline and candidate must be objects")
    policy_check = validate_gate_policy(rules)
    if not policy_check["valid"]:
        raise ValueError(f"invalid gate policy: {policy_check['issues']}")

    checks = []
    blocked = 0
    warned = 0
    deltas_all = []

    for rule in rules:
        metric = str(rule["metric"])
        direction = str(rule.get("direction", "higher_is_better"))
        severity = str(rule.get("severity", "block"))
        if metric not in baseline or metric not in candidate:
            status = severity
            checks.append({"metric": metric, "direction": direction, "status": status, "reason": "missing_metric_value"})
            if status == "block":
                blocked += 1
            else:
                warned += 1
            continue

        bval = float(baseline[metric])
        cval = float(candidate[metric])
        delta = round(cval - bval, 4)
        deltas_all.append(delta)
        failed_reasons = []

        if direction == "higher_is_better":
            max_drop = float(rule.get("max_drop", 0.0))
            if delta < -max_drop:
                failed_reasons.append(f"dropped {abs(delta):.4f} > max_drop {max_drop:.4f}")
            if "min_floor" in rule and cval < float(rule["min_floor"]):
                failed_reasons.append(f"candidate {cval:.4f} < min_floor {float(rule['min_floor']):.4f}")
        else:
            max_inc = float(rule.get("max_increase", 0.0))
            if delta > max_inc:
                failed_reasons.append(f"increased {delta:.4f} > max_increase {max_inc:.4f}")
            if "max_ceiling" in rule and cval > float(rule["max_ceiling"]):
                failed_reasons.append(f"candidate {cval:.4f} > max_ceiling {float(rule['max_ceiling']):.4f}")

        status = severity if failed_reasons else "pass"
        if status == "block":
            blocked += 1
        elif status == "warn":
            warned += 1

        checks.append(
            {
                "metric": metric,
                "direction": direction,
                "baseline": bval,
                "candidate": cval,
                "delta": delta,
                "status": status,
                "reason": "; ".join(failed_reasons) if failed_reasons else "within_threshold",
            }
        )

    slice_report = None
    if baseline_slices is not None and candidate_slices is not None:
        slice_report = compare_slices(baseline_slices, candidate_slices)
        if slice_report["regressed_slice_count"] > 0 and blocked == 0:
            warned += 1

    verdict = "block" if blocked > 0 else ("warn" if warned > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "release_approved": verdict != "block",
        "blocked_count": blocked,
        "warning_count": warned,
        "passed_count": sum(1 for c in checks if c["status"] == "pass"),
        "mean_delta": round(statistics.mean(deltas_all), 4) if deltas_all else 0.0,
        "checks": checks,
        "slice_comparison": slice_report,
    }


def render_ci_report_md(gate_result: dict[str, Any], title: str = "LLM Eval Release Gate") -> dict[str, Any]:
    """Render a compact Markdown CI scorecard from run_release_gate output."""
    if not isinstance(gate_result, dict) or "checks" not in gate_result:
        raise ValueError("gate_result must contain checks")
    verdict = str(gate_result.get("verdict", "unknown")).upper()
    lines = [
        f"## {title} — **{verdict}**",
        "",
        "| Metric | Baseline | Candidate | Delta | Status | Detail |",
        "| --- | ---: | ---: | ---: | --- | --- |",
    ]
    for c in gate_result["checks"]:
        b = c.get("baseline", "-")
        ca = c.get("candidate", "-")
        d = c.get("delta", "-")
        lines.append(f"| `{c['metric']}` | {b} | {ca} | {d} | **{c['status']}** | {c['reason']} |")

    srep = gate_result.get("slice_comparison")
    if isinstance(srep, dict) and srep.get("regressed_slices"):
        lines.append("")
        lines.append(f"Regressed slices: {', '.join(srep['regressed_slices'])}")

    return {"plugin_id": PLUGIN_ID, "verdict": verdict.lower(), "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "run_release_gate":
        return run_release_gate(
            baseline=args["baseline"],
            candidate=args["candidate"],
            rules=args["rules"],
            baseline_slices=args.get("baseline_slices"),
            candidate_slices=args.get("candidate_slices"),
        )
    if name == "compare_slices":
        return compare_slices(
            baseline_slices=args["baseline_slices"],
            candidate_slices=args["candidate_slices"],
            regression_threshold=float(args.get("regression_threshold", 0.03)),
        )
    if name == "validate_gate_policy":
        return validate_gate_policy(rules=args["rules"])
    if name == "render_ci_report_md":
        return render_ci_report_md(gate_result=args["gate_result"], title=str(args.get("title", "LLM Eval Release Gate")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="LLM Eval Regression & Release Gatekeeper CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
