"""Pure-stdlib cascading microservice timeout-budget and retry amplification calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-saga-timeout-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "propagate_deadlines",
        "description": "Propagate a root deadline budget across a sequential/parallel call tree.",
        "input_schema": {
            "type": "object",
            "required": ["root_budget_ms", "tree"],
            "properties": {
                "root_budget_ms": {"type": "number"},
                "overhead_ms": {"type": "number"},
                "tree": {"type": "object"},
            },
        },
    },
    {
        "name": "calc_retry_amplification",
        "description": "Compute worst-case and expected retry amplification across service hops.",
        "input_schema": {
            "type": "object",
            "required": ["hops"],
            "properties": {
                "hops": {"type": "array"},
                "base_rps": {"type": "number"},
                "budget_multiplier": {"type": "number"},
            },
        },
    },
    {
        "name": "recommend_hedge_cutoff",
        "description": "Recommend a hedged-request trigger cutoff and extra-load cost estimate.",
        "input_schema": {
            "type": "object",
            "required": ["p50_ms", "p95_ms", "p99_ms"],
            "properties": {
                "p50_ms": {"type": "number"},
                "p95_ms": {"type": "number"},
                "p99_ms": {"type": "number"},
                "max_extra_load_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "analyze_fanout_risk",
        "description": "Calculate joint tail timeout risk for parallel fan-out RPCs.",
        "input_schema": {
            "type": "object",
            "required": ["fanout", "per_call_timeout_prob"],
            "properties": {
                "fanout": {"type": "integer"},
                "per_call_timeout_prob": {"type": "number"},
                "required_quorum": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_timeout_tree",
        "description": "Audit a microservice call tree for inverted timeouts and retry storms.",
        "input_schema": {
            "type": "object",
            "required": ["root_budget_ms", "tree"],
            "properties": {
                "root_budget_ms": {"type": "number"},
                "tree": {"type": "object"},
                "max_safe_amplification": {"type": "number"},
            },
        },
    },
]


def _walk_deadline(
    node: dict[str, Any],
    parent_budget_ms: float,
    overhead_ms: float,
    path: str,
    violations: list[dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(node, dict) or not node.get("name"):
        raise ValueError("each tree node must be an object with a non-empty name")
    name = str(node["name"])
    full_path = f"{path}/{name}" if path else name
    self_timeout = node.get("timeout_ms")
    effective_budget = max(0.0, parent_budget_ms - overhead_ms)
    if self_timeout is not None:
        self_t = float(self_timeout)
        if self_t <= 0.0:
            raise ValueError(f"node {full_path} timeout_ms must be > 0")
        if self_t > parent_budget_ms:
            violations.append(
                {
                    "path": full_path,
                    "issue": "child_exceeds_parent",
                    "configured_ms": round(self_t, 2),
                    "parent_budget_ms": round(parent_budget_ms, 2),
                }
            )
        effective_budget = max(0.0, min(effective_budget, self_t - overhead_ms))

    children = node.get("children") or []
    mode = str(node.get("mode", "sequential")).lower()
    if mode not in {"sequential", "parallel"}:
        raise ValueError(f"node {full_path} mode must be sequential or parallel")

    child_results: list[dict[str, Any]] = []
    min_slack = effective_budget
    if children:
        if mode == "parallel":
            for child in children:
                sub = _walk_deadline(child, effective_budget, overhead_ms, full_path, violations)
                child_results.append(sub)
                min_slack = min(min_slack, sub["min_slack_ms"])
        else:
            remaining = effective_budget
            for child in children:
                sub = _walk_deadline(child, remaining, overhead_ms, full_path, violations)
                child_results.append(sub)
                est_used = float(child.get("estimated_ms", child.get("timeout_ms", 0.0)))
                remaining = max(0.0, remaining - est_used)
                min_slack = min(min_slack, sub["min_slack_ms"], remaining)
    else:
        est_ms = float(node.get("estimated_ms", 0.0))
        min_slack = effective_budget - est_ms
        if min_slack < 0.0:
            violations.append(
                {
                    "path": full_path,
                    "issue": "insufficient_budget",
                    "estimated_ms": round(est_ms, 2),
                    "effective_budget_ms": round(effective_budget, 2),
                }
            )

    return {
        "name": name,
        "path": full_path,
        "mode": mode,
        "parent_budget_ms": round(parent_budget_ms, 2),
        "effective_budget_ms": round(effective_budget, 2),
        "min_slack_ms": round(min_slack, 2),
        "children": child_results,
    }


def propagate_deadlines(args: dict[str, Any]) -> dict[str, Any]:
    """Propagate root deadline budget across nested sequential/parallel calls."""
    root_budget = float(args.get("root_budget_ms", 0.0))
    if root_budget <= 0.0:
        raise ValueError("root_budget_ms must be > 0")
    overhead_ms = max(0.0, float(args.get("overhead_ms", 5.0)))
    tree = args.get("tree")
    if not isinstance(tree, dict):
        raise ValueError("tree must be an object")

    violations: list[dict[str, Any]] = []
    report = _walk_deadline(tree, root_budget, overhead_ms, "", violations)
    return {
        "root_budget_ms": round(root_budget, 2),
        "overhead_ms": round(overhead_ms, 2),
        "valid": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "propagated_tree": report,
    }


def calc_retry_amplification(args: dict[str, Any]) -> dict[str, Any]:
    """Calculate worst-case and expected retry amplification across chained hops."""
    hops = args.get("hops")
    if not isinstance(hops, list) or not hops:
        raise ValueError("hops must be a non-empty list")
    base_rps = float(args.get("base_rps", 1.0))
    if base_rps <= 0.0:
        raise ValueError("base_rps must be > 0")
    budget_mult = float(args.get("budget_multiplier", 0.0))

    worst_factor = 1.0
    expected_factor = 1.0
    hop_breakdown: list[dict[str, Any]] = []

    for idx, raw in enumerate(hops):
        if not isinstance(raw, dict):
            raise ValueError(f"hops[{idx}] must be an object")
        svc = str(raw.get("service", f"hop_{idx}"))
        attempts = int(raw.get("max_attempts", 1))
        if attempts < 1:
            raise ValueError(f"hops[{idx}].max_attempts must be >= 1")
        fail_p = float(raw.get("failure_prob", 0.05))
        if not 0.0 <= fail_p <= 1.0:
            raise ValueError(f"hops[{idx}].failure_prob must be in [0, 1]")
        # Expected attempts under geometric truncation.
        if fail_p == 1.0:
            exp_attempts = float(attempts)
        else:
            exp_attempts = (1.0 - (fail_p ** attempts)) / (1.0 - fail_p)
        worst_factor *= attempts
        expected_factor *= exp_attempts
        hop_breakdown.append(
            {
                "service": svc,
                "max_attempts": attempts,
                "failure_prob": fail_p,
                "expected_attempts": round(exp_attempts, 4),
                "cumulative_worst_factor": round(worst_factor, 2),
                "cumulative_expected_factor": round(expected_factor, 4),
            }
        )

    capped_factor = worst_factor
    if budget_mult > 0.0:
        capped_factor = min(worst_factor, budget_mult)

    if worst_factor >= 16.0:
        risk = "critical"
    elif worst_factor >= 6.0:
        risk = "high"
    elif worst_factor >= 3.0:
        risk = "medium"
    else:
        risk = "low"

    return {
        "hop_count": len(hops),
        "worst_case_factor": round(worst_factor, 2),
        "budget_capped_factor": round(capped_factor, 2),
        "expected_factor": round(expected_factor, 4),
        "worst_case_rps": round(base_rps * capped_factor, 2),
        "expected_rps": round(base_rps * expected_factor, 2),
        "risk_level": risk,
        "hops": hop_breakdown,
    }


def recommend_hedge_cutoff(args: dict[str, Any]) -> dict[str, Any]:
    """Recommend a hedged-request trigger delay from latency percentiles."""
    p50 = float(args.get("p50_ms", 0.0))
    p95 = float(args.get("p95_ms", 0.0))
    p99 = float(args.get("p99_ms", 0.0))
    max_extra_pct = float(args.get("max_extra_load_pct", 5.0))

    if p50 <= 0.0 or p95 < p50 or p99 < p95:
        raise ValueError("require 0 < p50_ms <= p95_ms <= p99_ms")
    if not 0.5 <= max_extra_pct <= 50.0:
        raise ValueError("max_extra_load_pct must be in [0.5, 50.0]")

    # Linearly interpolate cutoff quantile between p95 (5% extra load) and p99 (1% extra load).
    if max_extra_pct <= 1.0:
        cutoff = p99
        est_load = 1.0
    elif max_extra_pct >= 5.0:
        cutoff = p95
        est_load = 5.0
    else:
        frac = (max_extra_pct - 1.0) / 4.0
        cutoff = p99 - frac * (p99 - p95)
        est_load = max_extra_pct

    tail_ratio = p99 / p50
    beneficial = tail_ratio >= 2.5
    return {
        "recommended_cutoff_ms": round(cutoff, 2),
        "estimated_extra_load_pct": round(est_load, 2),
        "tail_to_median_ratio": round(tail_ratio, 2),
        "hedging_beneficial": beneficial,
        "rationale": (
            "wide tail latency makes hedging effective"
            if beneficial
            else "tight latency distribution limits hedging benefit"
        ),
    }


def analyze_fanout_risk(args: dict[str, Any]) -> dict[str, Any]:
    """Compute tail timeout probability across N parallel RPC fan-outs."""
    fanout = int(args.get("fanout", 0))
    if fanout < 1:
        raise ValueError("fanout must be >= 1")
    prob = float(args.get("per_call_timeout_prob", 0.0))
    if not 0.0 <= prob <= 1.0:
        raise ValueError("per_call_timeout_prob must be in [0, 1]")
    quorum = int(args.get("required_quorum", fanout))
    if not 1 <= quorum <= fanout:
        raise ValueError("required_quorum must be within [1, fanout]")

    # Exact binomial probability of fewer than `quorum` calls completing in time.
    p_ok = 1.0 - prob
    fail_prob = 0.0
    for successes in range(quorum):
        comb = math.comb(fanout, successes)
        fail_prob += comb * (p_ok ** successes) * (prob ** (fanout - successes))

    all_fail_prob = 1.0 - (p_ok ** fanout)
    return {
        "fanout": fanout,
        "required_quorum": quorum,
        "per_call_timeout_prob": prob,
        "all_must_succeed_fail_prob": round(all_fail_prob, 6),
        "quorum_fail_prob": round(fail_prob, 6),
        "quorum_success_prob": round(1.0 - fail_prob, 6),
        "risk_level": "high" if fail_prob >= 0.05 else ("medium" if fail_prob >= 0.01 else "low"),
    }


def _collect_tree_audit(
    node: dict[str, Any],
    parent_budget: float,
    cum_attempts: int,
    findings: list[dict[str, str]],
    path: str,
) -> int:
    name = str(node.get("name", "node"))
    full_path = f"{path}/{name}" if path else name
    attempts = max(1, int(node.get("max_attempts", 1)))
    if attempts > 1 and not node.get("jitter", False):
        findings.append({"severity": "low", "issue": "retry_without_jitter", "detail": f"{full_path} retries without jitter"})
    timeout_val = node.get("timeout_ms")
    next_budget = parent_budget
    if timeout_val is not None:
        t_ms = float(timeout_val)
        if t_ms > parent_budget:
            findings.append({"severity": "high", "issue": "timeout_exceeds_parent", "detail": f"{full_path} timeout {t_ms}ms > parent {parent_budget}ms"})
        next_budget = min(parent_budget, t_ms)
    total_amp = cum_attempts * attempts
    max_amp = total_amp
    for child in node.get("children") or []:
        child_amp = _collect_tree_audit(child, next_budget, total_amp, findings, full_path)
        max_amp = max(max_amp, child_amp)
    return max_amp


def audit_timeout_tree(args: dict[str, Any]) -> dict[str, Any]:
    """Audit a call tree for inverted deadlines, retry storms, and missing jitter."""
    root_budget = float(args.get("root_budget_ms", 0.0))
    if root_budget <= 0.0:
        raise ValueError("root_budget_ms must be > 0")
    tree = args.get("tree")
    if not isinstance(tree, dict):
        raise ValueError("tree must be an object")
    max_safe_amp = float(args.get("max_safe_amplification", 8.0))

    findings: list[dict[str, str]] = []
    max_amp = _collect_tree_audit(tree, root_budget, 1, findings, "")
    if max_amp > max_safe_amp:
        findings.append(
            {
                "severity": "high",
                "issue": "retry_storm_risk",
                "detail": f"max retry amplification {max_amp}x exceeds safe limit {max_safe_amp}x",
            }
        )

    deductions = {"high": 28, "medium": 15, "low": 8}
    score = max(0, 100 - sum(deductions.get(f["severity"], 10) for f in findings))
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "grade": grade,
        "max_amplification": max_amp,
        "finding_count": len(findings),
        "findings": findings,
    }


_DISPATCH = {
    "propagate_deadlines": propagate_deadlines,
    "calc_retry_amplification": calc_retry_amplification,
    "recommend_hedge_cutoff": recommend_hedge_cutoff,
    "analyze_fanout_risk": analyze_fanout_risk,
    "audit_timeout_tree": audit_timeout_tree,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
