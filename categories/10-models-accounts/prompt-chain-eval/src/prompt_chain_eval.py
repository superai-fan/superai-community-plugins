"""Offline multi-step prompt-chain pipeline simulator."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-chain-eval"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_chain_contracts",
        "description": "Verify variable bindings, optional type annotations, and DAG ordering across prompt-chain steps.",
        "inputSchema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "initial_inputs": {"type": "array", "items": {"type": "string"}},
                "initial_types": {"type": "object"},
                "final_outputs": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "simulate_chain",
        "description": "Model step error propagation, retry/fallback recovery, and cumulative reliability.",
        "inputSchema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "initial_inputs": {"type": "array", "items": {"type": "string"}},
                "runs": {"type": "integer", "default": 1000},
            },
        },
    },
    {
        "name": "analyze_truncation_loss",
        "description": "Measure per-step and cumulative token truncation loss across bounded context windows.",
        "inputSchema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "initial_tokens": {"type": "integer", "default": 0},
                "loss_warn_threshold": {"type": "number", "default": 0.15},
            },
        },
    },
    {
        "name": "compute_waterfall",
        "description": "Compute step latency and cost waterfall with sequential vs critical-path totals.",
        "inputSchema": {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "initial_inputs": {"type": "array", "items": {"type": "string"}},
                "cost_budget_usd": {"type": "number"},
                "latency_budget_ms": {"type": "number"},
            },
        },
    },
]


def _validate_steps_list(steps: Any) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("'steps' must be a non-empty array of step objects.")
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"Step at index {idx} must be an object.")
        sid = str(raw.get("id", "")).strip()
        if not sid:
            raise ValueError(f"Step at index {idx} is missing a non-empty 'id'.")
        if sid in seen:
            raise ValueError(f"Duplicate step id: {sid}")
        seen.add(sid)
        inputs = [str(v).strip() for v in raw.get("inputs", []) if str(v).strip()]
        outputs = [str(v).strip() for v in raw.get("outputs", []) if str(v).strip()]
        normalized.append({**raw, "id": sid, "inputs": inputs, "outputs": outputs})
    return normalized


def _build_dependency_graph(
    steps: list[dict[str, Any]],
    initial_inputs: set[str],
) -> tuple[dict[str, set[str]], dict[str, set[str]], list[dict[str, Any]], dict[str, str]]:
    producers: dict[str, str] = {}
    issues: list[dict[str, Any]] = []
    for step in steps:
        for out_var in step["outputs"]:
            if out_var in producers:
                issues.append(
                    {
                        "code": "duplicate_output",
                        "step_id": step["id"],
                        "variable": out_var,
                        "message": f"Variable '{out_var}' produced by both '{producers[out_var]}' and '{step['id']}'.",
                    }
                )
            else:
                producers[out_var] = step["id"]

    deps: dict[str, set[str]] = {s["id"]: set() for s in steps}
    rev: dict[str, set[str]] = {s["id"]: set() for s in steps}
    for step in steps:
        for inp in step["inputs"]:
            if inp in initial_inputs:
                continue
            prod = producers.get(inp)
            if prod is None:
                issues.append(
                    {
                        "code": "missing_binding",
                        "step_id": step["id"],
                        "variable": inp,
                        "message": f"Step '{step['id']}' requires unbound variable '{inp}'.",
                    }
                )
            elif prod == step["id"]:
                issues.append(
                    {
                        "code": "self_dependency",
                        "step_id": step["id"],
                        "variable": inp,
                        "message": f"Step '{step['id']}' reads its own output '{inp}'.",
                    }
                )
                deps[step["id"]].add(prod)
                rev[prod].add(step["id"])
            else:
                deps[step["id"]].add(prod)
                rev[prod].add(step["id"])
    return deps, rev, issues, producers


def _topo_sort(deps: dict[str, set[str]], rev: dict[str, set[str]]) -> tuple[list[str], list[str]]:
    indeg = {sid: len(parents) for sid, parents in deps.items()}
    queue = deque(sid for sid, deg in indeg.items() if deg == 0)
    order: list[str] = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for nxt in rev.get(node, set()):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    cyclic = [sid for sid in deps if sid not in order]
    return order, cyclic


def _tool_validate_chain_contracts(args: dict[str, Any]) -> dict[str, Any]:
    steps = _validate_steps_list(args.get("steps"))
    initial_inputs = {str(v).strip() for v in args.get("initial_inputs", []) if str(v).strip()}
    initial_types = args.get("initial_types") if isinstance(args.get("initial_types"), dict) else {}
    final_outputs = [str(v).strip() for v in args.get("final_outputs", []) if str(v).strip()]

    deps, rev, issues, producers = _build_dependency_graph(steps, initial_inputs)
    order, cyclic = _topo_sort(deps, rev)
    warnings: list[dict[str, Any]] = []
    if cyclic:
        issues.append(
            {
                "code": "cycle_detected",
                "steps": sorted(cyclic),
                "message": f"Circular dependency involving steps: {', '.join(sorted(cyclic))}.",
            }
        )

    out_types: dict[str, str] = {str(k): str(v) for k, v in initial_types.items()}
    for step in steps:
        st_out_types = step.get("output_types") if isinstance(step.get("output_types"), dict) else {}
        for k, v in st_out_types.items():
            out_types[str(k)] = str(v)

    for step in steps:
        in_types = step.get("input_types") if isinstance(step.get("input_types"), dict) else {}
        for var, expected in in_types.items():
            actual = out_types.get(str(var))
            if actual is not None and actual != "any" and str(expected) != "any" and actual != str(expected):
                issues.append(
                    {
                        "code": "type_mismatch",
                        "step_id": step["id"],
                        "variable": str(var),
                        "expected": str(expected),
                        "actual": actual,
                        "message": f"Type mismatch for '{var}' in '{step['id']}': expected {expected}, got {actual}.",
                    }
                )

    consumed = {inp for step in steps for inp in step["inputs"]} | set(final_outputs)
    for out_var, prod_id in producers.items():
        if out_var not in consumed:
            warnings.append(
                {
                    "code": "unused_output",
                    "step_id": prod_id,
                    "variable": out_var,
                    "message": f"Output '{out_var}' from '{prod_id}' is never consumed.",
                }
            )
    for target in final_outputs:
        if target not in producers and target not in initial_inputs:
            issues.append(
                {
                    "code": "missing_final_output",
                    "variable": target,
                    "message": f"Declared final output '{target}' is not produced by any step.",
                }
            )

    return {
        "valid": len(issues) == 0,
        "step_count": len(steps),
        "execution_order": order,
        "cyclic_steps": sorted(cyclic),
        "issues": issues,
        "warnings": warnings,
    }


def _tool_simulate_chain(args: dict[str, Any]) -> dict[str, Any]:
    steps = _validate_steps_list(args.get("steps"))
    initial_inputs = {str(v).strip() for v in args.get("initial_inputs", []) if str(v).strip()}
    runs = int(args.get("runs", 1000))
    if runs <= 0:
        raise ValueError("'runs' must be a positive integer.")

    deps, rev, issues, _ = _build_dependency_graph(steps, initial_inputs)
    order, cyclic = _topo_sort(deps, rev)
    if cyclic:
        raise ValueError(f"Cannot simulate cyclic chain: {', '.join(sorted(cyclic))}")

    by_id = {s["id"]: s for s in steps}
    surviving_prob = 1.0
    step_reports: list[dict[str, Any]] = []
    highest_risk = ("", -1.0)
    fallback_covered = 0

    for sid in order:
        step = by_id[sid]
        fail_rate = float(step.get("error_rate", 0.0))
        if not 0.0 <= fail_rate <= 1.0:
            raise ValueError(f"Step '{sid}' error_rate must be within [0, 1].")
        retries = max(0, int(step.get("retries", 0)))
        has_fallback = bool(step.get("fallback_step") or step.get("has_fallback", False))
        fallback_success = float(step.get("fallback_success_rate", 0.85)) if has_fallback else 0.0
        fallback_success = max(0.0, min(1.0, fallback_success))
        if has_fallback:
            fallback_covered += 1

        after_retry_fail = fail_rate ** (retries + 1)
        effective_fail = after_retry_fail * (1.0 - fallback_success) if has_fallback else after_retry_fail
        step_success = 1.0 - effective_fail
        expected_failures = round(runs * surviving_prob * effective_fail, 2)
        if effective_fail > highest_risk[1]:
            highest_risk = (sid, effective_fail)
        surviving_prob *= step_success

        step_reports.append(
            {
                "id": sid,
                "raw_error_rate": round(fail_rate, 4),
                "retries": retries,
                "has_fallback": has_fallback,
                "effective_error_rate": round(effective_fail, 5),
                "step_success_prob": round(step_success, 5),
                "cumulative_success_prob": round(surviving_prob, 5),
                "expected_dropped_runs": expected_failures,
            }
        )

    return {
        "runs": runs,
        "contract_issue_count": len(issues),
        "end_to_end_success_prob": round(surviving_prob, 5),
        "expected_succeeded_runs": round(runs * surviving_prob, 2),
        "expected_failed_runs": round(runs * (1.0 - surviving_prob), 2),
        "fallback_coverage_ratio": round(fallback_covered / len(steps), 4),
        "weakest_step": highest_risk[0],
        "steps": step_reports,
    }


def _tool_analyze_truncation_loss(args: dict[str, Any]) -> dict[str, Any]:
    steps = _validate_steps_list(args.get("steps"))
    current_tokens = max(0, int(args.get("initial_tokens", 0)))
    warn_threshold = float(args.get("loss_warn_threshold", 0.15))
    if not 0.0 <= warn_threshold <= 1.0:
        raise ValueError("'loss_warn_threshold' must be within [0, 1].")

    retained_ratio = 1.0
    total_dropped = 0
    step_metrics: list[dict[str, Any]] = []
    flagged: list[str] = []

    for step in steps:
        sid = step["id"]
        in_tokens = int(step.get("input_tokens", current_tokens))
        if in_tokens < 0:
            raise ValueError(f"Step '{sid}' input_tokens cannot be negative.")
        overhead = max(0, int(step.get("prompt_overhead_tokens", 0)))
        max_ctx = step.get("max_input_tokens")
        expansion = float(step.get("output_expansion_ratio", 0.6))
        if expansion < 0.0:
            raise ValueError(f"Step '{sid}' output_expansion_ratio cannot be negative.")

        total_offered = in_tokens + overhead
        if max_ctx is None:
            kept = total_offered
            dropped = 0
            step_loss = 0.0
        else:
            limit = max(0, int(max_ctx))
            available = max(0, limit - overhead)
            dropped = max(0, in_tokens - available)
            kept = min(total_offered, limit)
            step_loss = (dropped / in_tokens) if in_tokens > 0 else 0.0

        retained_ratio *= 1.0 - step_loss
        total_dropped += dropped
        if step_loss >= warn_threshold:
            flagged.append(sid)

        effective_in = max(0, in_tokens - dropped)
        est_out = int(round(effective_in * expansion)) if "output_tokens" not in step else max(0, int(step["output_tokens"]))
        current_tokens = est_out

        step_metrics.append(
            {
                "id": sid,
                "input_tokens": in_tokens,
                "prompt_overhead_tokens": overhead,
                "max_input_tokens": max_ctx,
                "kept_tokens": kept,
                "dropped_tokens": dropped,
                "step_loss_ratio": round(step_loss, 4),
                "cumulative_retained_ratio": round(retained_ratio, 4),
                "output_tokens": est_out,
                "over_threshold": step_loss >= warn_threshold,
            }
        )

    return {
        "step_count": len(steps),
        "total_dropped_tokens": total_dropped,
        "cumulative_retained_ratio": round(retained_ratio, 4),
        "cumulative_loss_ratio": round(1.0 - retained_ratio, 4),
        "flagged_steps": flagged,
        "steps": step_metrics,
    }


def _tool_compute_waterfall(args: dict[str, Any]) -> dict[str, Any]:
    steps = _validate_steps_list(args.get("steps"))
    initial_inputs = {str(v).strip() for v in args.get("initial_inputs", []) if str(v).strip()}
    cost_budget = args.get("cost_budget_usd")
    latency_budget = args.get("latency_budget_ms")

    deps, rev, _, _ = _build_dependency_graph(steps, initial_inputs)
    order, cyclic = _topo_sort(deps, rev)
    if cyclic:
        raise ValueError(f"Cannot compute waterfall for cyclic chain: {', '.join(sorted(cyclic))}")

    by_id = {s["id"]: s for s in steps}
    earliest_start: dict[str, float] = {}
    earliest_end: dict[str, float] = {}
    seq_cursor = 0.0
    total_cost = 0.0
    rows: list[dict[str, Any]] = []

    for sid in order:
        step = by_id[sid]
        lat = max(0.0, float(step.get("latency_ms", 0.0)))
        in_tok = max(0, int(step.get("input_tokens", 0)))
        out_tok = max(0, int(step.get("output_tokens", 0)))
        if "cost_usd" in step:
            cost = max(0.0, float(step["cost_usd"]))
        else:
            in_rate = max(0.0, float(step.get("input_cost_per_1k", 0.0)))
            out_rate = max(0.0, float(step.get("output_cost_per_1k", 0.0)))
            cost = (in_tok / 1000.0) * in_rate + (out_tok / 1000.0) * out_rate

        parents = deps.get(sid, set())
        start_par = max((earliest_end[p] for p in parents), default=0.0)
        end_par = start_par + lat
        earliest_start[sid] = start_par
        earliest_end[sid] = end_par
        seq_start = seq_cursor
        seq_cursor += lat
        total_cost += cost
        rows.append(
            {
                "id": sid,
                "depends_on": sorted(parents),
                "latency_ms": round(lat, 2),
                "cost_usd": round(cost, 6),
                "parallel_start_ms": round(start_par, 2),
                "parallel_end_ms": round(end_par, 2),
                "sequential_start_ms": round(seq_start, 2),
                "sequential_end_ms": round(seq_cursor, 2),
            }
        )

    critical_ms = max(earliest_end.values(), default=0.0)
    critical_path: list[str] = []
    if rows:
        cur = max(earliest_end, key=lambda k: earliest_end[k])
        while cur:
            critical_path.append(cur)
            parents = deps.get(cur, set())
            cur = max(parents, key=lambda p: earliest_end[p]) if parents else ""
        critical_path.reverse()

    savings_ms = round(seq_cursor - critical_ms, 2)
    within_cost = True if cost_budget is None else total_cost <= float(cost_budget)
    within_latency = True if latency_budget is None else critical_ms <= float(latency_budget)
    for row in rows:
        row["latency_share_pct"] = round((row["latency_ms"] / seq_cursor) * 100.0, 2) if seq_cursor > 0 else 0.0
        row["cost_share_pct"] = round((row["cost_usd"] / total_cost) * 100.0, 2) if total_cost > 0 else 0.0

    return {
        "sequential_latency_ms": round(seq_cursor, 2),
        "critical_path_latency_ms": round(critical_ms, 2),
        "parallel_savings_ms": savings_ms,
        "critical_path": critical_path,
        "total_cost_usd": round(total_cost, 6),
        "within_cost_budget": within_cost,
        "within_latency_budget": within_latency,
        "steps": rows,
    }


_DISPATCH = {
    "validate_chain_contracts": _tool_validate_chain_contracts,
    "simulate_chain": _tool_simulate_chain,
    "analyze_truncation_loss": _tool_analyze_truncation_loss,
    "compute_waterfall": _tool_compute_waterfall,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Prompt Chain Evaluator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
