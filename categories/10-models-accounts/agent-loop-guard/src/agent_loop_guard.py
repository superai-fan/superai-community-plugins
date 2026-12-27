"""Pure-stdlib agent action-trace loop, oscillation, and thrash detector."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-loop-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_agent_loop",
        "description": "Detect exact repeats, A-B-A-B oscillations, error storms, and state stagnation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "repeat_threshold": {"type": "integer"},
                "error_threshold": {"type": "integer"},
                "stagnation_threshold": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "detect_oscillation",
        "description": "Scan an action sequence for periodic cycles such as A->B->A->B.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "max_period": {"type": "integer"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "measure_progress",
        "description": "Compute unique action/state progress ratios and longest zero-progress streak.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "evaluate_next_action",
        "description": "Decide allow/warn/block for a candidate next action given prior trace steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "history": {"type": "array", "items": {"type": "object"}},
                "next_action": {"type": "object"},
                "repeat_threshold": {"type": "integer"},
            },
            "required": ["history", "next_action"],
        },
    },
]


def _stable_hash(obj: Any) -> str:
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False) if isinstance(obj, (dict, list)) else str(obj)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _normalize_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list):
        raise ValueError("steps must be a list of objects")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"step[{idx}] must be an object")
        action = str(raw.get("action", raw.get("tool", "unknown"))).strip()
        args = raw.get("args", {})
        action_sig = _stable_hash({"action": action, "args": args})
        state_val = raw.get("state_hash", raw.get("state", raw.get("observation")))
        state_sig = _stable_hash(state_val) if state_val is not None else None
        status = str(raw.get("status", "ok")).lower()
        is_error = status in ("error", "failed", "timeout", "err") or bool(raw.get("error"))
        err_sig = _stable_hash(raw.get("error", status)) if is_error else None
        norm.append({
            "index": idx,
            "action": action,
            "action_sig": action_sig,
            "state_sig": state_sig,
            "is_error": is_error,
            "err_sig": err_sig,
        })
    return norm


def detect_oscillation(steps: list[dict[str, Any]], max_period: int = 4) -> dict[str, Any]:
    """Detect repeating periodic cycles of length 2..max_period at the tail or inside a trace."""
    if max_period < 2 or max_period > 10:
        raise ValueError("max_period must be in [2, 10]")
    norm = _normalize_steps(steps)
    sigs = [s["action_sig"] for s in norm]
    n = len(sigs)
    found: list[dict[str, Any]] = []

    for period in range(2, max_period + 1):
        if n < period * 2:
            continue
        for end in range(period * 2, n + 1):
            a = sigs[end - 2 * period : end - period]
            b = sigs[end - period : end]
            # Exclude degenerate constant runs (handled by exact repeat check).
            if a == b and len(set(a)) >= 2:
                found.append({
                    "period": period,
                    "start_index": end - 2 * period,
                    "end_index": end - 1,
                    "actions": [norm[i]["action"] for i in range(end - period, end)],
                })
                break

    return {
        "oscillation_detected": bool(found),
        "cycle_count": len(found),
        "cycles": found,
    }


def measure_progress(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure unique action ratio, state diversity, and longest zero-progress streak."""
    norm = _normalize_steps(steps)
    n = len(norm)
    if n == 0:
        return {
            "step_count": 0,
            "unique_action_ratio": 1.0,
            "unique_state_ratio": 1.0,
            "max_stagnation_streak": 0,
            "progress_score": 100.0,
        }
    unique_actions = len({s["action_sig"] for s in norm})
    state_items = [s["state_sig"] for s in norm if s["state_sig"] is not None]
    unique_states = len(set(state_items)) if state_items else 0
    action_ratio = unique_actions / n
    state_ratio = (unique_states / len(state_items)) if state_items else action_ratio

    max_streak = 0
    cur_streak = 0
    prev_state: str | None = None
    for s in norm:
        if s["state_sig"] is None:
            continue
        if prev_state is not None and s["state_sig"] == prev_state:
            cur_streak += 1
        else:
            prev_state = s["state_sig"]
            cur_streak = 0
        if cur_streak > max_streak:
            max_streak = cur_streak

    progress_score = round((0.45 * action_ratio + 0.55 * state_ratio) * 100.0, 1)
    return {
        "step_count": n,
        "unique_action_ratio": round(action_ratio, 4),
        "unique_state_ratio": round(state_ratio, 4),
        "max_stagnation_streak": max_streak,
        "progress_score": progress_score,
    }


def check_agent_loop(
    steps: list[dict[str, Any]],
    repeat_threshold: int = 3,
    error_threshold: int = 3,
    stagnation_threshold: int = 3,
) -> dict[str, Any]:
    """Evaluate an agent step trace for loops, oscillations, error storms, and stagnation."""
    if repeat_threshold < 2 or error_threshold < 2 or stagnation_threshold < 2:
        raise ValueError("thresholds must be >= 2")
    norm = _normalize_steps(steps)
    findings: list[dict[str, Any]] = []

    # 1. Exact consecutive repeats
    cur_run = 0
    prev_sig: str | None = None
    max_repeat = 0
    for s in norm:
        if s["action_sig"] == prev_sig:
            cur_run += 1
        else:
            prev_sig = s["action_sig"]
            cur_run = 1
        if cur_run > max_repeat:
            max_repeat = cur_run
        if cur_run == repeat_threshold:
            findings.append({
                "type": "exact_repeat_loop",
                "severity": "high",
                "action": s["action"],
                "step_index": s["index"],
                "count": cur_run,
                "detail": f"Action '{s['action']}' repeated {cur_run} consecutive times with identical args.",
            })

    # 2. Periodic oscillation (A->B->A->B)
    osc = detect_oscillation(steps)
    for cyc in osc["cycles"]:
        findings.append({
            "type": "oscillation_cycle",
            "severity": "high",
            "period": cyc["period"],
            "actions": cyc["actions"],
            "detail": f"Detected periodic cycle of length {cyc['period']}: {' -> '.join(cyc['actions'])}.",
        })

    # 3. Error retry storms
    err_run = 0
    max_err_run = 0
    for s in norm:
        if s["is_error"]:
            err_run += 1
            if err_run > max_err_run:
                max_err_run = err_run
            if err_run == error_threshold:
                findings.append({
                    "type": "error_retry_storm",
                    "severity": "high",
                    "step_index": s["index"],
                    "count": err_run,
                    "detail": f"{err_run} consecutive failed steps detected.",
                })
        else:
            err_run = 0

    # 4. Zero-progress state stagnation
    progress = measure_progress(steps)
    if progress["max_stagnation_streak"] >= stagnation_threshold - 1 and any(s["state_sig"] is not None for s in norm):
        findings.append({
            "type": "state_stagnation",
            "severity": "medium",
            "streak": progress["max_stagnation_streak"] + 1,
            "detail": f"State remained unchanged for {progress['max_stagnation_streak'] + 1} steps.",
        })

    has_high = any(f["severity"] == "high" for f in findings)
    has_med = any(f["severity"] == "medium" for f in findings)
    if len([f for f in findings if f["severity"] == "high"]) >= 2 or max_repeat >= repeat_threshold + 1 or max_err_run >= error_threshold + 1:
        intervention = "stop"
        reason = "Severe loop or retry storm detected; halt execution and escalate."
    elif has_high:
        intervention = "replan"
        reason = "Loop or error-storm detected; force strategy pivot before continuing."
    elif has_med:
        intervention = "replan"
        reason = "Zero-progress state stagnation detected; summarize context and try an alternate approach."
    else:
        intervention = "continue"
        reason = "No loop or thrashing patterns detected."

    return {
        "step_count": len(norm),
        "loop_detected": bool(findings),
        "intervention": intervention,
        "reason": reason,
        "max_repeat_run": max_repeat,
        "max_error_streak": max_err_run,
        "progress": progress,
        "finding_count": len(findings),
        "findings": findings,
    }


def evaluate_next_action(
    history: list[dict[str, Any]],
    next_action: dict[str, Any],
    repeat_threshold: int = 3,
) -> dict[str, Any]:
    """Decide allow/warn/block for a candidate next action given history."""
    if not isinstance(next_action, dict):
        raise ValueError("next_action must be an object")
    combined = list(history) + [next_action]
    check = check_agent_loop(combined, repeat_threshold=repeat_threshold)
    if check["intervention"] == "stop":
        decision = "block"
    elif check["intervention"] == "replan":
        decision = "warn"
    else:
        decision = "allow"
    return {
        "decision": decision,
        "intervention": check["intervention"],
        "reason": check["reason"],
        "finding_count": check["finding_count"],
        "findings": check["findings"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "check_agent_loop":
            result = check_agent_loop(
                steps=args["steps"],
                repeat_threshold=int(args.get("repeat_threshold", 3)),
                error_threshold=int(args.get("error_threshold", 3)),
                stagnation_threshold=int(args.get("stagnation_threshold", 3)),
            )
        elif tool_name == "detect_oscillation":
            result = detect_oscillation(args["steps"], max_period=int(args.get("max_period", 4)))
        elif tool_name == "measure_progress":
            result = measure_progress(args["steps"])
        elif tool_name == "evaluate_next_action":
            result = evaluate_next_action(
                history=args["history"],
                next_action=args["next_action"],
                repeat_threshold=int(args.get("repeat_threshold", 3)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Agent action-trace loop & thrash guard")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
