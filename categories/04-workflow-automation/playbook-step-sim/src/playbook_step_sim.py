"""Pure-stdlib deterministic operational playbook and runbook step simulator."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-playbook-step-sim"

_VALID_KINDS = ("command", "verify", "manual_gate", "rollback")
_TERMINAL_TARGETS = {"END", "ABORT", "SUCCESS", "FAIL"}
_MISSING = object()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_playbook",
        "description": "Validate playbook step kinds, IDs, transition targets, and reachability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "playbook": {"type": "object"},
            },
            "required": ["playbook"],
        },
    },
    {
        "name": "simulate_playbook",
        "description": "Deterministically simulate branching playbook execution with preconditions and overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "playbook": {"type": "object"},
                "context": {"type": "object"},
                "step_outcomes": {"type": "object"},
                "gate_approvals": {"type": "object"},
                "max_steps": {"type": "integer", "minimum": 1, "maximum": 200},
            },
            "required": ["playbook"],
        },
    },
    {
        "name": "trace_failure_paths",
        "description": "Sweep failures across every command/verify step to confirm safe rollback or exit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "playbook": {"type": "object"},
                "context": {"type": "object"},
            },
            "required": ["playbook"],
        },
    },
    {
        "name": "render_checklist",
        "description": "Render a Markdown operational runbook checklist from a playbook definition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "playbook": {"type": "object"},
            },
            "required": ["playbook"],
        },
    },
    {
        "name": "audit_playbook_safety",
        "description": "Score playbook safety guardrails: gates, verification, rollback links, and timeouts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "playbook": {"type": "object"},
            },
            "required": ["playbook"],
        },
    },
]


def _check_precondition(pre: dict[str, Any] | None, ctx: dict[str, Any]) -> tuple[bool, str]:
    if not pre:
        return (True, "no_precondition")
    if not isinstance(pre, dict):
        raise ValueError("precondition must be an object")
    for field, cond in pre.items():
        actual = ctx.get(field, _MISSING)
        if isinstance(cond, dict) and len(cond) == 1:
            op, expected = next(iter(cond.items()))
            op = str(op).strip().lower()
        else:
            op, expected = "eq", cond
        if op == "exists":
            present = actual is not _MISSING and actual is not None
            if present != bool(expected):
                return (False, f"{field} exists={present} != {bool(expected)}")
            continue
        if actual is _MISSING:
            return (False, f"{field} missing")
        if op == "eq" and actual != expected:
            return (False, f"{field}={actual!r} != {expected!r}")
        if op == "neq" and actual == expected:
            return (False, f"{field}={actual!r} == {expected!r}")
        if op == "in" and (not isinstance(expected, list) or actual not in expected):
            return (False, f"{field}={actual!r} not in {expected!r}")
        if op in ("gt", "gte", "lt", "lte"):
            lhs, rhs = float(actual), float(expected)
            ok = (
                lhs > rhs if op == "gt"
                else lhs >= rhs if op == "gte"
                else lhs < rhs if op == "lt"
                else lhs <= rhs
            )
            if not ok:
                return (False, f"{field}={lhs} failed {op} {rhs}")
    return (True, "matched")


def _extract_steps(playbook: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(playbook, dict):
        raise ValueError("playbook must be an object")
    steps = playbook.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("playbook.steps must be a non-empty list")
    return steps


def validate_playbook(playbook: dict[str, Any]) -> dict[str, Any]:
    """Validate playbook schema, transitions, step kinds, and reachability."""
    errors: list[str] = []
    warnings: list[str] = []
    try:
        steps = _extract_steps(playbook)
    except ValueError as exc:
        return {"valid": False, "step_count": 0, "errors": [str(exc)], "warnings": []}

    by_id: dict[str, dict[str, Any]] = {}
    for idx, s in enumerate(steps):
        if not isinstance(s, dict):
            errors.append(f"step[{idx}] must be an object")
            continue
        sid = str(s.get("id") or f"step_{idx + 1}").strip()
        if sid in by_id:
            errors.append(f"duplicate step id: '{sid}'")
        by_id[sid] = s
        kind = str(s.get("kind", "command")).strip().lower()
        if kind not in _VALID_KINDS:
            errors.append(f"step '{sid}': kind must be one of {_VALID_KINDS}")

    valid_targets = set(by_id.keys()) | _TERMINAL_TARGETS
    adj: dict[str, list[str]] = {sid: [] for sid in by_id}
    for sid, s in by_id.items():
        for field in ("on_success", "on_failure", "on_skip"):
            tgt = s.get(field)
            if tgt is None:
                continue
            tgt_s = str(tgt).strip()
            if tgt_s not in valid_targets:
                errors.append(f"step '{sid}': {field} references unknown target '{tgt_s}'")
            elif tgt_s in by_id:
                adj[sid].append(tgt_s)

    start_id = str(playbook.get("entry") or next(iter(by_id.keys())))
    if start_id not in by_id:
        errors.append(f"entry step '{start_id}' not found")
        unreachable: list[str] = []
    else:
        seen = {start_id}
        q: deque[str] = deque([start_id])
        while q:
            cur = q.popleft()
            for nxt in adj.get(cur, []):
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        unreachable = sorted(set(by_id.keys()) - seen)
        for u in unreachable:
            warnings.append(f"step '{u}' is unreachable from entry '{start_id}'")

    return {
        "valid": len(errors) == 0,
        "name": str(playbook.get("name", "unnamed")),
        "entry": start_id,
        "step_count": len(by_id),
        "unreachable_steps": unreachable,
        "errors": errors,
        "warnings": warnings,
    }


def simulate_playbook(
    playbook: dict[str, Any],
    context: dict[str, Any] | None = None,
    step_outcomes: dict[str, str] | None = None,
    gate_approvals: dict[str, bool] | None = None,
    max_steps: int = 50,
) -> dict[str, Any]:
    """Simulate deterministic execution of a branching operational playbook."""
    val = validate_playbook(playbook)
    if not val["valid"]:
        raise ValueError("Invalid playbook: " + "; ".join(val["errors"]))
    if max_steps < 1:
        raise ValueError("max_steps must be >= 1")

    steps = _extract_steps(playbook)
    by_id: dict[str, dict[str, Any]] = {}
    order_ids: list[str] = []
    for idx, s in enumerate(steps):
        sid = str(s.get("id") or f"step_{idx + 1}").strip()
        by_id[sid] = s
        order_ids.append(sid)

    ctx = context or {}
    outcomes = step_outcomes or {}
    approvals = gate_approvals or {}
    cur_id: str | None = val["entry"]
    trace: list[dict[str, Any]] = []
    elapsed_sec = 0.0
    rollback_used = False
    final_status = "succeeded"

    for _ in range(max_steps):
        if cur_id is None or cur_id in ("END", "SUCCESS"):
            final_status = "rolled_back" if rollback_used else "succeeded"
            break
        if cur_id in ("ABORT", "FAIL"):
            final_status = "rolled_back" if rollback_used else "failed"
            break

        step = by_id[cur_id]
        kind = str(step.get("kind", "command")).strip().lower()
        dur = float(step.get("duration_sec", 5.0))
        pre_ok, pre_reason = _check_precondition(step.get("precondition"), ctx)

        if not pre_ok:
            nxt = step.get("on_skip")
            if nxt is None:
                pos = order_ids.index(cur_id)
                cand = order_ids[pos + 1] if (pos + 1 < len(order_ids) and kind != "rollback") else None
                cand_kind = str(by_id[cand].get("kind", "command")).lower() if cand else ""
                nxt = cand if (cand and cand_kind != "rollback") else "END"
            trace.append({
                "step": cur_id,
                "kind": kind,
                "status": "skipped",
                "reason": pre_reason,
                "duration_sec": 0.0,
                "next": str(nxt),
            })
            cur_id = str(nxt)
            continue

        elapsed_sec += dur
        if kind == "manual_gate":
            approved = bool(approvals.get(cur_id, False))
            if not approved:
                trace.append({
                    "step": cur_id,
                    "kind": kind,
                    "status": "awaiting_approval",
                    "reason": "manual gate not approved",
                    "duration_sec": round(dur, 2),
                    "next": None,
                })
                final_status = "blocked_on_gate"
                break
            step_result = "pass"
        elif kind == "rollback":
            rollback_used = True
            step_result = str(outcomes.get(cur_id, "pass")).strip().lower()
        else:
            step_result = str(outcomes.get(cur_id, "pass")).strip().lower()

        if step_result == "pass":
            nxt = step.get("on_success")
            if nxt is None:
                pos = order_ids.index(cur_id)
                cand = order_ids[pos + 1] if (pos + 1 < len(order_ids) and kind != "rollback") else None
                cand_kind = str(by_id[cand].get("kind", "command")).lower() if cand else ""
                nxt = cand if (cand and cand_kind != "rollback") else "END"
            trace.append({
                "step": cur_id,
                "kind": kind,
                "status": "passed",
                "action": step.get("action", ""),
                "duration_sec": round(dur, 2),
                "next": str(nxt),
            })
            cur_id = str(nxt)
        else:
            nxt = step.get("on_failure")
            if nxt is None:
                trace.append({
                    "step": cur_id,
                    "kind": kind,
                    "status": "failed",
                    "action": step.get("action", ""),
                    "duration_sec": round(dur, 2),
                    "next": "ABORT",
                })
                final_status = "rolled_back" if rollback_used else "failed"
                break
            trace.append({
                "step": cur_id,
                "kind": kind,
                "status": "failed",
                "action": step.get("action", ""),
                "duration_sec": round(dur, 2),
                "next": str(nxt),
            })
            cur_id = str(nxt)
    else:
        final_status = "loop_limit"

    return {
        "playbook": val["name"],
        "final_status": final_status,
        "rollback_executed": rollback_used,
        "executed_steps": len(trace),
        "total_duration_sec": round(elapsed_sec, 2),
        "trace": trace,
    }


def trace_failure_paths(playbook: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sweep failure injection across every non-rollback step."""
    val = validate_playbook(playbook)
    if not val["valid"]:
        raise ValueError("Invalid playbook: " + "; ".join(val["errors"]))
    steps = _extract_steps(playbook)
    approvals = {
        str(s.get("id") or f"step_{i + 1}"): True
        for i, s in enumerate(steps)
        if str(s.get("kind", "command")).lower() == "manual_gate"
    }
    paths: list[dict[str, Any]] = []
    for idx, s in enumerate(steps):
        sid = str(s.get("id") or f"step_{idx + 1}").strip()
        kind = str(s.get("kind", "command")).strip().lower()
        if kind in ("rollback", "manual_gate"):
            continue
        sim = simulate_playbook(playbook, context=context, step_outcomes={sid: "fail"}, gate_approvals=approvals)
        paths.append({
            "fail_at_step": sid,
            "final_status": sim["final_status"],
            "rollback_executed": sim["rollback_executed"],
            "total_duration_sec": sim["total_duration_sec"],
            "path": [t["step"] for t in sim["trace"]],
        })
    return {
        "playbook": val["name"],
        "tested_count": len(paths),
        "rollback_covered_count": sum(1 for p in paths if p["rollback_executed"]),
        "loop_detected": any(p["final_status"] == "loop_limit" for p in paths),
        "paths": paths,
    }


def render_checklist(playbook: dict[str, Any]) -> dict[str, Any]:
    """Render a Markdown operational runbook checklist."""
    val = validate_playbook(playbook)
    if not val["valid"]:
        raise ValueError("Invalid playbook: " + "; ".join(val["errors"]))
    steps = _extract_steps(playbook)
    lines = [f"# Playbook Checklist: {val['name']}", ""]
    for idx, s in enumerate(steps, start=1):
        sid = str(s.get("id") or f"step_{idx}")
        kind = str(s.get("kind", "command")).lower()
        action = str(s.get("action") or s.get("description") or sid)
        extra: list[str] = []
        if s.get("timeout_sec") is not None:
            extra.append(f"timeout={s['timeout_sec']}s")
        if s.get("on_failure"):
            extra.append(f"on_failure->{s['on_failure']}")
        meta = f" ({', '.join(extra)})" if extra else ""
        lines.append(f"- [ ] **{idx}. [{kind}] `{sid}`**: {action}{meta}")
    return {"playbook": val["name"], "step_count": len(steps), "markdown": "\n".join(lines)}


def audit_playbook_safety(playbook: dict[str, Any]) -> dict[str, Any]:
    """Score playbook guardrails: gates, verification, rollback links, and timeouts."""
    steps = _extract_steps(playbook)
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    kinds = [str(s.get("kind", "command")).lower() for s in steps]
    if "command" in kinds and "verify" not in kinds:
        add("medium", "missing_verify_step", "Include at least one verify step after operational actions.")
    if "command" in kinds and "rollback" not in kinds:
        add("high", "missing_rollback_step", "Define a rollback step for recovery on failure.")
    if any(bool(s.get("destructive", False)) for s in steps) and "manual_gate" not in kinds:
        add("high", "destructive_without_gate", "Add a manual_gate before destructive steps.")
    for idx, s in enumerate(steps):
        sid = str(s.get("id") or f"step_{idx + 1}")
        kind = str(s.get("kind", "command")).lower()
        if kind == "command" and not s.get("on_failure"):
            add("medium", "unhandled_failure", f"Command step '{sid}' has no on_failure transition.")
        if s.get("timeout_sec") is None and kind in ("command", "verify"):
            add("low", "missing_timeout", f"Step '{sid}' lacks timeout_sec annotation.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_playbook":
            result = validate_playbook(args["playbook"])
        elif tool_name == "simulate_playbook":
            result = simulate_playbook(
                playbook=args["playbook"],
                context=args.get("context"),
                step_outcomes=args.get("step_outcomes"),
                gate_approvals=args.get("gate_approvals"),
                max_steps=int(args.get("max_steps", 50)),
            )
        elif tool_name == "trace_failure_paths":
            result = trace_failure_paths(args["playbook"], args.get("context"))
        elif tool_name == "render_checklist":
            result = render_checklist(args["playbook"])
        elif tool_name == "audit_playbook_safety":
            result = audit_playbook_safety(args["playbook"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Operational playbook step simulator")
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
