"""Pure-stdlib distributed Saga orchestration, reverse compensation, and idempotency simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-saga-compensate-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_saga",
        "description": "Validate saga step definitions, pivot placement, and compensation metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "simulate_saga",
        "description": "Simulate forward execution and reverse compensation rollback with failure injection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "fail_at_step": {"type": "string"},
                "fail_compensate_at": {"type": "string"},
                "step_retries": {"type": "object"},
                "fail_counts": {"type": "object"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "audit_idempotency",
        "description": "Audit saga steps for missing idempotency flags, retry safety, and rollback gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "compute_rollback_plan",
        "description": "Compute exact reverse compensation execution plan for a failing step.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "fail_at_step": {"type": "string"},
            },
            "required": ["steps", "fail_at_step"],
        },
    },
    {
        "name": "compare_failure_scenarios",
        "description": "Sweep failure injection across every saga step plus the happy path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
]


def _normalize_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list of objects")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"step[{idx}] must be an object")
        sid = str(raw.get("id") or f"step_{idx + 1}").strip()
        if sid in seen:
            raise ValueError(f"duplicate step id: '{sid}'")
        seen.add(sid)
        forward = str(raw.get("forward", "")).strip()
        if not forward:
            raise ValueError(f"step '{sid}': 'forward' action name is required")
        compensate = raw.get("compensate")
        comp_name = str(compensate).strip() if compensate else None
        dur_ms = float(raw.get("duration_ms", 100.0))
        comp_dur_ms = float(raw.get("compensate_duration_ms", dur_ms))
        if dur_ms < 0 or comp_dur_ms < 0:
            raise ValueError(f"step '{sid}': durations must be >= 0")
        out.append({
            "index": idx,
            "id": sid,
            "forward": forward,
            "compensate": comp_name,
            "duration_ms": dur_ms,
            "compensate_duration_ms": comp_dur_ms,
            "pivot": bool(raw.get("pivot", False)),
            "retryable": bool(raw.get("retryable", False)),
            "max_retries": int(raw.get("max_retries", 0)),
            "idempotent": bool(raw.get("idempotent", False)),
            "compensate_idempotent": bool(raw.get("compensate_idempotent", raw.get("idempotent", False))),
            "side_effect": bool(raw.get("side_effect", True)),
        })
    return out


def validate_saga(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate saga structure, pivot placement, and compensation coverage."""
    errors: list[str] = []
    warnings: list[str] = []
    try:
        norm = _normalize_steps(steps)
    except ValueError as exc:
        return {"valid": False, "step_count": 0, "pivot_step": None, "errors": [str(exc)], "warnings": []}

    pivots = [s for s in norm if s["pivot"]]
    if len(pivots) > 1:
        errors.append(f"at most one pivot step is recommended/allowed, found {[p['id'] for p in pivots]}")
    pivot_idx = pivots[0]["index"] if pivots else None

    for s in norm:
        if pivot_idx is not None and s["index"] < pivot_idx and s["side_effect"] and not s["compensate"]:
            warnings.append(f"pre-pivot step '{s['id']}' has side_effect=True but no compensate handler")
        if pivot_idx is not None and s["index"] > pivot_idx and s["compensate"]:
            warnings.append(f"post-pivot step '{s['id']}' defines compensate handler that will be unreachable in forward-recovery mode")
        if s["pivot"] and s["compensate"]:
            warnings.append(f"pivot step '{s['id']}' should normally be non-compensatable")
        if s["max_retries"] > 0 and not s["idempotent"]:
            warnings.append(f"step '{s['id']}' allows retries without idempotent=True")
        if s["side_effect"] and not s["compensate"] and not s["pivot"] and pivot_idx is None:
            warnings.append(f"step '{s['id']}' has no compensate handler")

    return {
        "valid": len(errors) == 0,
        "step_count": len(norm),
        "pivot_step": pivots[0]["id"] if pivots else None,
        "compensatable_count": sum(1 for s in norm if s["compensate"]),
        "errors": errors,
        "warnings": warnings,
    }


def simulate_saga(
    steps: list[dict[str, Any]],
    fail_at_step: str | None = None,
    fail_compensate_at: str | None = None,
    step_retries: dict[str, int] | None = None,
    fail_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Run a deterministic saga simulation with optional failure injection and rollback."""
    norm = _normalize_steps(steps)
    by_id = {s["id"]: s for s in norm}
    if fail_at_step is not None and fail_at_step not in by_id:
        raise ValueError(f"fail_at_step '{fail_at_step}' not found in saga steps")
    if fail_compensate_at is not None and fail_compensate_at not in by_id:
        raise ValueError(f"fail_compensate_at '{fail_compensate_at}' not found in saga steps")

    retries_map = step_retries or {}
    fails_map = fail_counts or {}
    timeline: list[dict[str, Any]] = []
    completed: list[dict[str, Any]] = []
    compensated_ids: list[str] = []
    skipped_comp_ids: list[str] = []
    clock_ms = 0.0
    passed_pivot = False
    failed_step_id: str | None = None

    for step in norm:
        sid = step["id"]
        max_att = 1 + max(0, int(retries_map.get(sid, step["max_retries"])))
        injected_fails = int(fails_map.get(sid, 0))
        succeeded = False

        for attempt in range(1, max_att + 1):
            start_ms = clock_ms
            clock_ms += step["duration_ms"]
            should_fail = (sid == fail_at_step) or (attempt <= injected_fails)
            if not should_fail:
                succeeded = True
                timeline.append({
                    "phase": "forward",
                    "step": sid,
                    "action": step["forward"],
                    "attempt": attempt,
                    "status": "succeeded",
                    "start_ms": round(start_ms, 2),
                    "end_ms": round(clock_ms, 2),
                })
                completed.append(step)
                if step["pivot"]:
                    passed_pivot = True
                break
            timeline.append({
                "phase": "forward",
                "step": sid,
                "action": step["forward"],
                "attempt": attempt,
                "status": "failed",
                "start_ms": round(start_ms, 2),
                "end_ms": round(clock_ms, 2),
            })

        if not succeeded:
            failed_step_id = sid
            break

    if failed_step_id is None:
        return {
            "final_status": "completed",
            "failed_step": None,
            "passed_pivot": passed_pivot,
            "completed_steps": [s["id"] for s in completed],
            "compensated_steps": [],
            "skipped_compensations": [],
            "total_elapsed_ms": round(clock_ms, 2),
            "timeline": timeline,
        }

    # Failure after pivot step triggers forward recovery (no rollback past pivot).
    if passed_pivot:
        return {
            "final_status": "forward_recovery_required",
            "failed_step": failed_step_id,
            "passed_pivot": True,
            "completed_steps": [s["id"] for s in completed],
            "compensated_steps": [],
            "skipped_compensations": [s["id"] for s in completed],
            "total_elapsed_ms": round(clock_ms, 2),
            "timeline": timeline,
        }

    comp_failed_at: str | None = None
    for step in reversed(completed):
        sid = step["id"]
        if not step["compensate"]:
            skipped_comp_ids.append(sid)
            timeline.append({
                "phase": "compensate",
                "step": sid,
                "action": None,
                "attempt": 0,
                "status": "skipped_no_handler",
                "start_ms": round(clock_ms, 2),
                "end_ms": round(clock_ms, 2),
            })
            continue
        start_ms = clock_ms
        clock_ms += step["compensate_duration_ms"]
        if sid == fail_compensate_at:
            comp_failed_at = sid
            timeline.append({
                "phase": "compensate",
                "step": sid,
                "action": step["compensate"],
                "attempt": 1,
                "status": "failed",
                "start_ms": round(start_ms, 2),
                "end_ms": round(clock_ms, 2),
            })
            break
        compensated_ids.append(sid)
        timeline.append({
            "phase": "compensate",
            "step": sid,
            "action": step["compensate"],
            "attempt": 1,
            "status": "compensated",
            "start_ms": round(start_ms, 2),
            "end_ms": round(clock_ms, 2),
        })

    final_status = "compensation_failed" if comp_failed_at else "compensated"
    return {
        "final_status": final_status,
        "failed_step": failed_step_id,
        "compensation_failed_at": comp_failed_at,
        "passed_pivot": False,
        "completed_steps": [s["id"] for s in completed],
        "compensated_steps": compensated_ids,
        "skipped_compensations": skipped_comp_ids,
        "total_elapsed_ms": round(clock_ms, 2),
        "timeline": timeline,
    }


def audit_idempotency(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit saga steps for idempotency and safe compensation guarantees."""
    norm = _normalize_steps(steps)
    findings: list[dict[str, str]] = []
    score = 100

    def add_finding(severity: str, step_id: str, code: str, message: str) -> None:
        nonlocal score
        penalty = 20 if severity == "high" else 10 if severity == "medium" else 4
        score = max(0, score - penalty)
        findings.append({"severity": severity, "step": step_id, "code": code, "message": message})

    pivot_seen = False
    for step in norm:
        sid = step["id"]
        if step["pivot"]:
            pivot_seen = True
        if step["side_effect"] and not step["idempotent"]:
            sev = "high" if step["max_retries"] > 0 or step["retryable"] else "medium"
            add_finding(sev, sid, "forward_not_idempotent", f"Step '{sid}' performs a side effect without idempotent=True.")
        if step["compensate"] and not step["compensate_idempotent"]:
            add_finding("high", sid, "compensate_not_idempotent", f"Compensation '{step['compensate']}' is not marked idempotent.")
        if step["side_effect"] and not step["compensate"] and not step["pivot"] and not pivot_seen:
            add_finding("high", sid, "missing_compensation", f"Compensatable step '{sid}' lacks a compensation handler.")
        if pivot_seen and step["side_effect"] and not step["retryable"] and not step["pivot"]:
            add_finding("low", sid, "post_pivot_not_retryable", f"Post-pivot step '{sid}' should be retryable for forward recovery.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "findings": findings,
    }


def compute_rollback_plan(steps: list[dict[str, Any]], fail_at_step: str) -> dict[str, Any]:
    """Compute the exact reverse compensation plan when failing at fail_at_step."""
    norm = _normalize_steps(steps)
    ids = [s["id"] for s in norm]
    if fail_at_step not in ids:
        raise ValueError(f"fail_at_step '{fail_at_step}' not found in saga steps")

    fail_idx = ids.index(fail_at_step)
    completed = norm[:fail_idx]
    pivot_hit = any(s["pivot"] for s in completed)

    if pivot_hit:
        return {
            "fail_at_step": fail_at_step,
            "mode": "forward_recovery",
            "rollback_steps": [],
            "gaps": [],
            "estimated_rollback_ms": 0.0,
            "unaffected_steps": [s["id"] for s in norm[fail_idx + 1:]],
        }

    rollback_steps: list[dict[str, Any]] = []
    gaps: list[str] = []
    total_ms = 0.0
    for step in reversed(completed):
        if step["compensate"]:
            rollback_steps.append({
                "step": step["id"],
                "compensate": step["compensate"],
                "compensate_duration_ms": round(step["compensate_duration_ms"], 2),
                "idempotent": step["compensate_idempotent"],
            })
            total_ms += step["compensate_duration_ms"]
        elif step["side_effect"]:
            gaps.append(step["id"])

    return {
        "fail_at_step": fail_at_step,
        "mode": "reverse_rollback",
        "rollback_steps": rollback_steps,
        "gaps": gaps,
        "estimated_rollback_ms": round(total_ms, 2),
        "unaffected_steps": [s["id"] for s in norm[fail_idx + 1:]],
    }


def compare_failure_scenarios(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Sweep failure injection across all steps plus the happy path."""
    norm = _normalize_steps(steps)
    scenarios: list[dict[str, Any]] = []
    happy = simulate_saga(steps)
    scenarios.append({
        "scenario": "happy_path",
        "fail_at_step": None,
        "final_status": happy["final_status"],
        "compensated_count": 0,
        "skipped_comp_count": 0,
        "total_elapsed_ms": happy["total_elapsed_ms"],
    })
    for step in norm:
        sim = simulate_saga(steps, fail_at_step=step["id"])
        scenarios.append({
            "scenario": f"fail_{step['id']}",
            "fail_at_step": step["id"],
            "final_status": sim["final_status"],
            "compensated_count": len(sim["compensated_steps"]),
            "skipped_comp_count": len(sim["skipped_compensations"]),
            "total_elapsed_ms": sim["total_elapsed_ms"],
        })
    worst = max(scenarios, key=lambda sc: sc["total_elapsed_ms"])
    return {
        "scenario_count": len(scenarios),
        "worst_case_scenario": worst["scenario"],
        "worst_case_elapsed_ms": worst["total_elapsed_ms"],
        "forward_recovery_scenarios": sum(1 for sc in scenarios if sc["final_status"] == "forward_recovery_required"),
        "scenarios": scenarios,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_saga":
            result = validate_saga(args["steps"])
        elif tool_name == "simulate_saga":
            result = simulate_saga(
                args["steps"],
                fail_at_step=args.get("fail_at_step"),
                fail_compensate_at=args.get("fail_compensate_at"),
                step_retries=args.get("step_retries"),
                fail_counts=args.get("fail_counts"),
            )
        elif tool_name == "audit_idempotency":
            result = audit_idempotency(args["steps"])
        elif tool_name == "compute_rollback_plan":
            result = compute_rollback_plan(args["steps"], str(args["fail_at_step"]))
        elif tool_name == "compare_failure_scenarios":
            result = compare_failure_scenarios(args["steps"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Distributed Saga compensation simulator")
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
