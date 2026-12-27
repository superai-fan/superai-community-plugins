"""Pure-stdlib deterministic chaos fault-injection schedule planner and safety auditor."""

from __future__ import annotations

import argparse
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-chaos-fault-sched"

_FAULT_TYPES = ("latency_spike", "error_drop", "partition", "cpu_throttle")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_fault_schedule",
        "description": "Generate deterministic seeded fault-injection windows under blast-radius caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {"type": "array", "items": {"type": "string"}},
                "fault_types": {"type": "array", "items": {"type": "string"}},
                "horizon_sec": {"type": "number", "minimum": 60},
                "window_duration_sec": {"type": "number", "minimum": 10},
                "window_count": {"type": "integer", "minimum": 1, "maximum": 100},
                "max_blast_pct": {"type": "number", "minimum": 1, "maximum": 100},
                "seed": {"type": "integer"},
                "blackouts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["targets"],
        },
    },
    {
        "name": "verify_abort_triggers",
        "description": "Verify abort triggers and safe duration caps across fault windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "windows": {"type": "array", "items": {"type": "object"}},
                "max_window_sec": {"type": "number", "minimum": 1},
            },
            "required": ["windows"],
        },
    },
    {
        "name": "compute_coverage_score",
        "description": "Compute resilience coverage across target services and fault types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "windows": {"type": "array", "items": {"type": "object"}},
                "targets": {"type": "array", "items": {"type": "string"}},
                "fault_types": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["windows", "targets"],
        },
    },
    {
        "name": "detect_fault_collisions",
        "description": "Detect overlapping fault windows exceeding concurrency or blast-radius caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "windows": {"type": "array", "items": {"type": "object"}},
                "max_concurrent_faults": {"type": "integer", "minimum": 1},
                "max_combined_blast_pct": {"type": "number", "minimum": 1, "maximum": 100},
            },
            "required": ["windows"],
        },
    },
    {
        "name": "audit_chaos_plan",
        "description": "Score a chaos plan across abort triggers, collisions, and coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "windows": {"type": "array", "items": {"type": "object"}},
                "targets": {"type": "array", "items": {"type": "string"}},
                "max_concurrent_faults": {"type": "integer", "minimum": 1},
                "max_combined_blast_pct": {"type": "number", "minimum": 1, "maximum": 100},
            },
            "required": ["windows", "targets"],
        },
    },
]


def _in_blackout(start_s: float, end_s: float, blackouts: list[dict[str, Any]]) -> bool:
    for bw in blackouts:
        bs, be = float(bw.get("start_sec", 0.0)), float(bw.get("end_sec", 0.0))
        if start_s < be and end_s > bs:
            return True
    return False


def generate_fault_schedule(
    targets: list[str],
    fault_types: list[str] | None = None,
    horizon_sec: float = 3600.0,
    window_duration_sec: float = 120.0,
    window_count: int = 4,
    max_blast_pct: float = 15.0,
    seed: int = 42,
    blackouts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate deterministic non-overlapping fault-injection windows under blast caps."""
    if not isinstance(targets, list) or not targets:
        raise ValueError("targets must be a non-empty list of service names")
    if horizon_sec < window_duration_sec or window_duration_sec <= 0 or window_count < 1:
        raise ValueError("invalid horizon_sec, window_duration_sec, or window_count")
    if not (1.0 <= max_blast_pct <= 100.0):
        raise ValueError("max_blast_pct must be in [1, 100]")

    f_types = list(fault_types) if fault_types else list(_FAULT_TYPES)
    if not f_types:
        raise ValueError("fault_types must be non-empty")
    bw_list = blackouts or []
    rng = random.Random(seed)
    windows: list[dict[str, Any]] = []
    slot_span = horizon_sec / window_count

    for idx in range(window_count):
        target = str(targets[idx % len(targets)])
        ftype = str(f_types[idx % len(f_types)])
        base_start = idx * slot_span
        max_jitter = max(0.0, slot_span - window_duration_sec)
        start_s = base_start + rng.uniform(0.0, max_jitter)
        end_s = start_s + window_duration_sec
        if _in_blackout(start_s, end_s, bw_list):
            continue
        blast = round(rng.uniform(max(1.0, max_blast_pct * 0.4), max_blast_pct), 2)
        windows.append({
            "id": f"fault_{idx + 1}",
            "target": target,
            "fault_type": ftype,
            "start_sec": round(start_s, 1),
            "end_sec": round(end_s, 1),
            "duration_sec": round(window_duration_sec, 1),
            "blast_pct": blast,
            "abort_trigger": {
                "max_error_rate": 0.05,
                "max_p95_ms": 800,
                "auto_rollback": True,
            },
        })

    return {
        "seed": seed,
        "horizon_sec": horizon_sec,
        "requested_windows": window_count,
        "window_count": len(windows),
        "skipped_for_blackout": window_count - len(windows),
        "windows": windows,
    }


def verify_abort_triggers(windows: list[dict[str, Any]], max_window_sec: float = 600.0) -> dict[str, Any]:
    """Verify every fault window defines valid abort triggers and safe durations."""
    if not isinstance(windows, list):
        raise ValueError("windows must be a list of objects")
    issues: list[dict[str, str]] = []
    for idx, w in enumerate(windows):
        wid = str(w.get("id") or f"fault_{idx + 1}")
        dur = float(w.get("duration_sec", float(w.get("end_sec", 0)) - float(w.get("start_sec", 0))))
        if dur <= 0:
            issues.append({"window": wid, "severity": "high", "code": "invalid_duration", "message": "duration_sec must be > 0."})
        elif dur > max_window_sec:
            issues.append({"window": wid, "severity": "medium", "code": "excessive_duration", "message": f"Duration {dur}s exceeds {max_window_sec}s cap."})
        trig = w.get("abort_trigger")
        if not isinstance(trig, dict):
            issues.append({"window": wid, "severity": "high", "code": "missing_abort_trigger", "message": "Fault window lacks abort_trigger configuration."})
            continue
        if not bool(trig.get("auto_rollback", False)):
            issues.append({"window": wid, "severity": "high", "code": "no_auto_rollback", "message": "abort_trigger.auto_rollback must be True."})
        if trig.get("max_error_rate") is None and trig.get("max_p95_ms") is None:
            issues.append({"window": wid, "severity": "medium", "code": "no_metric_threshold", "message": "Define max_error_rate or max_p95_ms threshold."})

    return {
        "valid": not any(i["severity"] == "high" for i in issues),
        "window_count": len(windows),
        "issue_count": len(issues),
        "issues": issues,
    }


def compute_coverage_score(
    windows: list[dict[str, Any]],
    targets: list[str],
    fault_types: list[str] | None = None,
) -> dict[str, Any]:
    """Compute service and fault-type coverage percentages and blind spots."""
    if not isinstance(targets, list) or not targets:
        raise ValueError("targets must be a non-empty list")
    all_targets = {str(t) for t in targets}
    all_types = {str(f) for f in (fault_types if fault_types else _FAULT_TYPES)}
    hit_targets = {str(w.get("target")) for w in windows if w.get("target") in all_targets}
    hit_types = {str(w.get("fault_type")) for w in windows if w.get("fault_type") in all_types}

    t_pct = len(hit_targets) / len(all_targets) * 100.0
    f_pct = len(hit_types) / len(all_types) * 100.0 if all_types else 100.0
    overall = round(t_pct * 0.6 + f_pct * 0.4, 2)
    return {
        "coverage_score": overall,
        "target_coverage_pct": round(t_pct, 2),
        "fault_type_coverage_pct": round(f_pct, 2),
        "uncovered_targets": sorted(all_targets - hit_targets),
        "uncovered_fault_types": sorted(all_types - hit_types),
    }


def detect_fault_collisions(
    windows: list[dict[str, Any]],
    max_concurrent_faults: int = 1,
    max_combined_blast_pct: float = 25.0,
) -> dict[str, Any]:
    """Sweep fault window intervals to flag concurrency and combined blast-radius spikes."""
    if max_concurrent_faults < 1:
        raise ValueError("max_concurrent_faults must be >= 1")
    events: list[tuple[float, int, float, str]] = []
    for idx, w in enumerate(windows):
        wid = str(w.get("id") or f"fault_{idx + 1}")
        st, en = float(w["start_sec"]), float(w["end_sec"])
        blast = float(w.get("blast_pct", 10.0))
        events.append((st, 1, blast, wid))
        events.append((en, -1, -blast, wid))
    # Process end events before start events at the exact same timestamp.
    events.sort(key=lambda e: (e[0], e[1]))

    active: set[str] = set()
    cur_blast = 0.0
    peak_conc = 0
    peak_blast = 0.0
    collisions: list[dict[str, Any]] = []

    for ts, delta, blast_d, wid in events:
        if delta == 1:
            active.add(wid)
            cur_blast += blast_d
            peak_conc = max(peak_conc, len(active))
            peak_blast = max(peak_blast, cur_blast)
            if len(active) > max_concurrent_faults or cur_blast > max_combined_blast_pct + 1e-6:
                collisions.append({
                    "at_sec": round(ts, 1),
                    "active_windows": sorted(active),
                    "concurrent_count": len(active),
                    "combined_blast_pct": round(cur_blast, 2),
                })
        else:
            active.discard(wid)
            cur_blast = max(0.0, cur_blast + blast_d)

    return {
        "has_collisions": len(collisions) > 0,
        "peak_concurrent": peak_conc,
        "peak_combined_blast_pct": round(peak_blast, 2),
        "collision_count": len(collisions),
        "collisions": collisions,
    }


def audit_chaos_plan(
    windows: list[dict[str, Any]],
    targets: list[str],
    max_concurrent_faults: int = 1,
    max_combined_blast_pct: float = 25.0,
) -> dict[str, Any]:
    """Run a combined abort-trigger, collision, and coverage audit."""
    trig = verify_abort_triggers(windows)
    col = detect_fault_collisions(windows, max_concurrent_faults, max_combined_blast_pct)
    cov = compute_coverage_score(windows, targets)
    score = 100
    for i in trig["issues"]:
        score -= 20 if i["severity"] == "high" else 8
    if col["has_collisions"]:
        score -= 25
    if cov["coverage_score"] < 70:
        score -= 15
    score = max(0, score)
    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "triggers": trig,
        "collisions": col,
        "coverage": cov,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_fault_schedule":
            result = generate_fault_schedule(
                targets=args["targets"],
                fault_types=args.get("fault_types"),
                horizon_sec=float(args.get("horizon_sec", 3600.0)),
                window_duration_sec=float(args.get("window_duration_sec", 120.0)),
                window_count=int(args.get("window_count", 4)),
                max_blast_pct=float(args.get("max_blast_pct", 15.0)),
                seed=int(args.get("seed", 42)),
                blackouts=args.get("blackouts"),
            )
        elif tool_name == "verify_abort_triggers":
            result = verify_abort_triggers(args["windows"], float(args.get("max_window_sec", 600.0)))
        elif tool_name == "compute_coverage_score":
            result = compute_coverage_score(args["windows"], args["targets"], args.get("fault_types"))
        elif tool_name == "detect_fault_collisions":
            result = detect_fault_collisions(
                args["windows"],
                int(args.get("max_concurrent_faults", 1)),
                float(args.get("max_combined_blast_pct", 25.0)),
            )
        elif tool_name == "audit_chaos_plan":
            result = audit_chaos_plan(
                args["windows"],
                args["targets"],
                int(args.get("max_concurrent_faults", 1)),
                float(args.get("max_combined_blast_pct", 25.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Chaos fault schedule planner")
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
