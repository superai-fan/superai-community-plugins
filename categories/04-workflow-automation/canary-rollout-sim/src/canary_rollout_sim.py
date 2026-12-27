"""Pure-stdlib progressive canary release guardrail evaluator and rollout state machine."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-canary-rollout-sim"

_DEFAULT_STEPS = [5, 10, 25, 50, 100]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_canary_metrics",
        "description": "Compare canary vs baseline error rates (z-test) and p95 latency against guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "canary": {"type": "object"},
                "min_requests": {"type": "integer", "minimum": 1},
                "z_threshold": {"type": "number", "minimum": 0.5},
                "max_latency_delta_pct": {"type": "number", "minimum": 0},
                "max_error_rate": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": ["baseline", "canary"],
        },
    },
    {
        "name": "step_rollout_machine",
        "description": "Advance a canary rollout state machine (promote, hold, rollback, complete).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps_pct": {"type": "array", "items": {"type": "number"}},
                "current_stage_index": {"type": "integer", "minimum": 0},
                "verdict": {"type": "string", "enum": ["pass", "inconclusive", "fail"]},
                "consecutive_pass": {"type": "integer", "minimum": 0},
                "consecutive_fail": {"type": "integer", "minimum": 0},
                "promote_after_passes": {"type": "integer", "minimum": 1},
                "rollback_after_fails": {"type": "integer", "minimum": 1},
            },
            "required": ["current_stage_index", "verdict"],
        },
    },
    {
        "name": "simulate_rollout_trace",
        "description": "Replay time-series canary snapshots through the rollout state machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshots": {"type": "array", "items": {"type": "object"}},
                "steps_pct": {"type": "array", "items": {"type": "number"}},
                "promote_after_passes": {"type": "integer", "minimum": 1},
                "rollback_after_fails": {"type": "integer", "minimum": 1},
                "min_requests": {"type": "integer", "minimum": 1},
                "z_threshold": {"type": "number", "minimum": 0.5},
                "max_latency_delta_pct": {"type": "number", "minimum": 0},
            },
            "required": ["snapshots"],
        },
    },
    {
        "name": "compute_exposure_risk",
        "description": "Calculate traffic exposure and expected extra errors across rollout stages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_rps": {"type": "number", "minimum": 0.1},
                "steps_pct": {"type": "array", "items": {"type": "number"}},
                "stage_duration_min": {"type": "number", "minimum": 0.1},
                "canary_error_rate": {"type": "number", "minimum": 0, "maximum": 1},
                "baseline_error_rate": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": ["total_rps", "canary_error_rate"],
        },
    },
    {
        "name": "audit_canary_policy",
        "description": "Audit a canary rollout policy for risky step jumps or missing guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _round(val: float, digits: int = 4) -> float:
    return round(float(val), digits)


def _normal_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def evaluate_canary_metrics(
    baseline: dict[str, Any],
    canary: dict[str, Any],
    min_requests: int = 100,
    z_threshold: float = 1.96,
    max_latency_delta_pct: float = 20.0,
    max_error_rate: float = 0.05,
) -> dict[str, Any]:
    """Evaluate canary vs baseline metrics using two-proportion z-test and latency delta."""
    b_req = int(baseline.get("requests", 0))
    b_err = int(baseline.get("errors", 0))
    c_req = int(canary.get("requests", 0))
    c_err = int(canary.get("errors", 0))
    if b_req < 0 or c_req < 0 or b_err < 0 or c_err < 0 or b_err > b_req or c_err > c_req:
        raise ValueError("invalid requests/errors counts")

    if b_req < min_requests or c_req < min_requests:
        return {
            "verdict": "inconclusive",
            "reason": "insufficient_sample_size",
            "min_requests": min_requests,
            "baseline_requests": b_req,
            "canary_requests": c_req,
            "risk_score": 30,
        }

    p_b = b_err / b_req
    p_c = c_err / c_req
    p_pool = (b_err + c_err) / (b_req + c_req)
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / b_req + 1.0 / c_req)) if 0.0 < p_pool < 1.0 else 0.0
    z_score = ((p_c - p_b) / se) if se > 0 else (10.0 if p_c > p_b else 0.0)
    p_value = _normal_sf(z_score)

    err_sig_worse = z_score >= z_threshold
    err_abs_breach = p_c > max_error_rate and p_c > p_b

    b_lat = float(baseline.get("p95_ms", 0.0))
    c_lat = float(canary.get("p95_ms", 0.0))
    lat_delta_pct = ((c_lat - b_lat) / b_lat * 100.0) if b_lat > 0 else 0.0
    lat_breach = b_lat > 0 and lat_delta_pct > max_latency_delta_pct

    reasons: list[str] = []
    if err_sig_worse:
        reasons.append(f"error_rate_regression_z={z_score:.2f}")
    if err_abs_breach:
        reasons.append(f"error_rate_above_cap={p_c:.4f}")
    if lat_breach:
        reasons.append(f"p95_latency_regression={lat_delta_pct:.1f}%")

    verdict = "fail" if reasons else "pass"
    risk = 0
    if p_c > p_b:
        risk += min(50, int(max(0.0, z_score) * 15))
    if lat_delta_pct > 0:
        risk += min(40, int(lat_delta_pct))
    if verdict == "fail":
        risk = max(risk, 70)

    return {
        "verdict": verdict,
        "reasons": reasons,
        "baseline_error_rate": _round(p_b, 5),
        "canary_error_rate": _round(p_c, 5),
        "z_score": _round(z_score, 3),
        "one_sided_p_value": _round(p_value, 5),
        "latency_delta_pct": _round(lat_delta_pct, 2),
        "risk_score": min(100, risk),
    }


def step_rollout_machine(
    current_stage_index: int,
    verdict: str,
    steps_pct: list[float] | None = None,
    consecutive_pass: int = 0,
    consecutive_fail: int = 0,
    promote_after_passes: int = 1,
    rollback_after_fails: int = 1,
) -> dict[str, Any]:
    """Compute the next progressive rollout action given the current guardrail verdict."""
    steps = list(steps_pct) if steps_pct else list(_DEFAULT_STEPS)
    if not steps or any(s <= 0 or s > 100 for s in steps):
        raise ValueError("steps_pct must contain values in (0, 100]")
    if not (0 <= current_stage_index < len(steps)):
        raise ValueError("current_stage_index out of range")
    if verdict not in ("pass", "inconclusive", "fail"):
        raise ValueError("verdict must be 'pass', 'inconclusive', or 'fail'")

    c_pass = consecutive_pass
    c_fail = consecutive_fail
    next_idx = current_stage_index

    if verdict == "pass":
        c_pass += 1
        c_fail = 0
        if c_pass >= promote_after_passes:
            if current_stage_index + 1 >= len(steps):
                action = "complete"
                next_pct = 100.0
            else:
                action = "promote"
                next_idx = current_stage_index + 1
                next_pct = float(steps[next_idx])
            c_pass = 0
        else:
            action = "hold"
            next_pct = float(steps[current_stage_index])
    elif verdict == "fail":
        c_fail += 1
        c_pass = 0
        if c_fail >= rollback_after_fails:
            action = "rollback"
            next_idx = -1
            next_pct = 0.0
        else:
            action = "hold"
            next_pct = float(steps[current_stage_index])
    else:
        action = "hold"
        next_pct = float(steps[current_stage_index])

    return {
        "action": action,
        "previous_stage_index": current_stage_index,
        "previous_pct": float(steps[current_stage_index]),
        "next_stage_index": next_idx,
        "next_pct": next_pct,
        "consecutive_pass": c_pass,
        "consecutive_fail": c_fail,
    }


def simulate_rollout_trace(
    snapshots: list[dict[str, Any]],
    steps_pct: list[float] | None = None,
    promote_after_passes: int = 1,
    rollback_after_fails: int = 1,
    min_requests: int = 100,
    z_threshold: float = 1.96,
    max_latency_delta_pct: float = 20.0,
) -> dict[str, Any]:
    """Replay canary metric snapshots through the rollout state machine."""
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("snapshots must be a non-empty list")
    steps = list(steps_pct) if steps_pct else list(_DEFAULT_STEPS)
    stage_idx = 0
    c_pass = 0
    c_fail = 0
    trace: list[dict[str, Any]] = []
    final_status = "in_progress"
    exposed_requests = 0

    for tick, snap in enumerate(snapshots):
        ev = evaluate_canary_metrics(
            snap["baseline"],
            snap["canary"],
            min_requests=min_requests,
            z_threshold=z_threshold,
            max_latency_delta_pct=max_latency_delta_pct,
        )
        exposed_requests += int(snap["canary"].get("requests", 0))
        step_res = step_rollout_machine(
            current_stage_index=stage_idx,
            verdict=ev["verdict"],
            steps_pct=steps,
            consecutive_pass=c_pass,
            consecutive_fail=c_fail,
            promote_after_passes=promote_after_passes,
            rollback_after_fails=rollback_after_fails,
        )
        trace.append({
            "tick": tick,
            "stage_pct": float(steps[stage_idx]),
            "verdict": ev["verdict"],
            "action": step_res["action"],
            "next_pct": step_res["next_pct"],
            "risk_score": ev["risk_score"],
        })
        c_pass = step_res["consecutive_pass"]
        c_fail = step_res["consecutive_fail"]
        if step_res["action"] == "rollback":
            final_status = "rolled_back"
            break
        if step_res["action"] == "complete":
            final_status = "completed"
            break
        stage_idx = step_res["next_stage_index"]

    return {
        "final_status": final_status,
        "final_pct": trace[-1]["next_pct"],
        "ticks_evaluated": len(trace),
        "canary_exposed_requests": exposed_requests,
        "trace": trace,
    }


def compute_exposure_risk(
    total_rps: float,
    canary_error_rate: float,
    steps_pct: list[float] | None = None,
    stage_duration_min: float = 10.0,
    baseline_error_rate: float = 0.005,
) -> dict[str, Any]:
    """Calculate cumulative traffic exposure and extra errors across rollout stages."""
    if total_rps <= 0 or stage_duration_min <= 0:
        raise ValueError("total_rps and stage_duration_min must be > 0")
    steps = list(steps_pct) if steps_pct else list(_DEFAULT_STEPS)
    excess_rate = max(0.0, canary_error_rate - baseline_error_rate)
    stages: list[dict[str, Any]] = []
    cum_req = 0.0
    cum_err = 0.0

    for pct in steps:
        req = total_rps * (pct / 100.0) * (stage_duration_min * 60.0)
        extra_err = req * excess_rate
        cum_req += req
        cum_err += extra_err
        stages.append({
            "pct": pct,
            "stage_canary_requests": round(req, 1),
            "stage_extra_errors": round(extra_err, 2),
        })

    return {
        "total_canary_requests": round(cum_req, 1),
        "total_extra_errors": round(cum_err, 2),
        "excess_error_rate": _round(excess_rate, 5),
        "stages": stages,
    }


def audit_canary_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit a canary rollout policy for step jumps and missing guardrails."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    steps = policy.get("steps_pct", [])
    if not isinstance(steps, list) or len(steps) < 2:
        add("high", "insufficient_stages", "Define at least 2 rollout stages (e.g., [5, 25, 100]).")
    else:
        if float(steps[0]) > 20:
            add("high", "large_initial_canary", f"Initial canary step {steps[0]}% exceeds 20%.")
        for i in range(1, len(steps)):
            if float(steps[i]) <= float(steps[i - 1]):
                add("high", "non_increasing_steps", "Rollout steps_pct must strictly increase.")
            elif float(steps[i]) > float(steps[i - 1]) * 5:
                add("medium", "steep_step_jump", f"Jump from {steps[i - 1]}% to {steps[i]}% exceeds 5x.")

    if not bool(policy.get("auto_rollback", False)):
        add("high", "missing_auto_rollback", "Enable auto_rollback on guardrail breaches.")
    if int(policy.get("min_requests", 0)) < 100:
        add("medium", "low_sample_floor", "Set min_requests >= 100 for reliable guardrail comparisons.")
    if policy.get("max_latency_delta_pct") is None:
        add("medium", "missing_latency_gate", "Configure max_latency_delta_pct alongside error-rate checks.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_canary_metrics":
            result = evaluate_canary_metrics(
                args["baseline"],
                args["canary"],
                min_requests=int(args.get("min_requests", 100)),
                z_threshold=float(args.get("z_threshold", 1.96)),
                max_latency_delta_pct=float(args.get("max_latency_delta_pct", 20.0)),
                max_error_rate=float(args.get("max_error_rate", 0.05)),
            )
        elif tool_name == "step_rollout_machine":
            result = step_rollout_machine(
                current_stage_index=int(args["current_stage_index"]),
                verdict=str(args["verdict"]),
                steps_pct=args.get("steps_pct"),
                consecutive_pass=int(args.get("consecutive_pass", 0)),
                consecutive_fail=int(args.get("consecutive_fail", 0)),
                promote_after_passes=int(args.get("promote_after_passes", 1)),
                rollback_after_fails=int(args.get("rollback_after_fails", 1)),
            )
        elif tool_name == "simulate_rollout_trace":
            result = simulate_rollout_trace(
                args["snapshots"],
                steps_pct=args.get("steps_pct"),
                promote_after_passes=int(args.get("promote_after_passes", 1)),
                rollback_after_fails=int(args.get("rollback_after_fails", 1)),
                min_requests=int(args.get("min_requests", 100)),
                z_threshold=float(args.get("z_threshold", 1.96)),
                max_latency_delta_pct=float(args.get("max_latency_delta_pct", 20.0)),
            )
        elif tool_name == "compute_exposure_risk":
            result = compute_exposure_risk(
                total_rps=float(args["total_rps"]),
                canary_error_rate=float(args["canary_error_rate"]),
                steps_pct=args.get("steps_pct"),
                stage_duration_min=float(args.get("stage_duration_min", 10.0)),
                baseline_error_rate=float(args.get("baseline_error_rate", 0.005)),
            )
        elif tool_name == "audit_canary_policy":
            result = audit_canary_policy(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Canary rollout guardrail simulator")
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
