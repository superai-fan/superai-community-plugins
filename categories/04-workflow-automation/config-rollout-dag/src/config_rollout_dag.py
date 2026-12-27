"""Pure-stdlib multi-ring phased configuration rollout planner."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-config-rollout-dag"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_rollout_dag",
        "description": "Validate deployment ring IDs, dependencies, cycles, and traffic/soak parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rings"],
        },
    },
    {
        "name": "build_rollout_timeline",
        "description": "Compute topological deployment waves, soak timeline, and total duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rings": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rings"],
        },
    },
    {
        "name": "check_blast_radius",
        "description": "Check single-ring and per-wave traffic exposure against blast-radius caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rings": {"type": "array", "items": {"type": "object"}},
                "max_first_wave_pct": {"type": "number", "minimum": 0.1, "maximum": 100},
                "max_wave_delta_pct": {"type": "number", "minimum": 0.1, "maximum": 100},
            },
            "required": ["rings"],
        },
    },
    {
        "name": "evaluate_auto_halt",
        "description": "Evaluate observed ring metrics against auto-halt thresholds and list blocked rings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rings": {"type": "array", "items": {"type": "object"}},
                "ring_id": {"type": "string"},
                "metrics": {"type": "object"},
                "thresholds": {"type": "object"},
            },
            "required": ["rings", "ring_id", "metrics"],
        },
    },
    {
        "name": "export_rollout_plan",
        "description": "Export a phased config rollout plan with waves, blast-radius check, and Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rings": {"type": "array", "items": {"type": "object"}},
                "plan_name": {"type": "string"},
                "max_first_wave_pct": {"type": "number", "minimum": 0.1, "maximum": 100},
                "max_wave_delta_pct": {"type": "number", "minimum": 0.1, "maximum": 100},
            },
            "required": ["rings"],
        },
    },
]


def _normalize_rings(rings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(rings, list) or not rings:
        raise ValueError("rings must be a non-empty list of objects")
    errors: list[str] = []
    norm: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, r in enumerate(rings):
        if not isinstance(r, dict):
            errors.append(f"ring[{idx}] must be an object")
            continue
        rid = str(r.get("id", "")).strip()
        if not rid:
            errors.append(f"ring[{idx}]: 'id' is required")
            continue
        if rid in seen:
            errors.append(f"duplicate ring id: '{rid}'")
            continue
        seen.add(rid)
        pct = float(r.get("traffic_pct", 0.0))
        soak = float(r.get("soak_min", 15.0))
        deploy = float(r.get("deploy_min", 5.0))
        if not (0.0 < pct <= 100.0):
            errors.append(f"ring '{rid}': traffic_pct must be in (0, 100]")
        if soak < 0 or deploy < 0:
            errors.append(f"ring '{rid}': soak_min and deploy_min must be >= 0")
        deps = r.get("depends_on", [])
        if not isinstance(deps, list):
            errors.append(f"ring '{rid}': depends_on must be a list")
            deps = []
        norm.append({
            "id": rid,
            "region": str(r.get("region", "global")),
            "traffic_pct": pct,
            "soak_min": soak,
            "deploy_min": deploy,
            "depends_on": [str(d).strip() for d in deps],
        })

    ids = {r["id"] for r in norm}
    for r in norm:
        for d in r["depends_on"]:
            if d not in ids:
                errors.append(f"ring '{r['id']}' depends on unknown ring '{d}'")
            if d == r["id"]:
                errors.append(f"ring '{r['id']}' cannot depend on itself")
    return (norm, errors)


def _topo_waves(norm: list[dict[str, Any]]) -> tuple[list[list[str]], list[str]]:
    indeg = {r["id"]: len(set(r["depends_on"])) for r in norm}
    children: dict[str, list[str]] = {r["id"]: [] for r in norm}
    for r in norm:
        for d in set(r["depends_on"]):
            if d in children:
                children[d].append(r["id"])
    ready = sorted(rid for rid, deg in indeg.items() if deg == 0)
    waves: list[list[str]] = []
    processed = 0
    while ready:
        waves.append(ready)
        nxt: list[str] = []
        for rid in ready:
            processed += 1
            for ch in children[rid]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    nxt.append(ch)
        ready = sorted(nxt)
    cycled = sorted(rid for rid, deg in indeg.items() if deg > 0)
    return (waves, cycled)


def validate_rollout_dag(rings: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate deployment rings, dependencies, cycles, and traffic sum."""
    try:
        norm, errors = _normalize_rings(rings)
    except (TypeError, ValueError) as exc:
        return {"valid": False, "ring_count": 0, "cycle_nodes": [], "errors": [str(exc)], "warnings": []}
    waves, cycled = _topo_waves(norm) if not errors else ([], [])
    if cycled:
        errors.append(f"dependency cycle detected involving: {cycled}")
    warnings: list[str] = []
    total_pct = round(sum(r["traffic_pct"] for r in norm), 2)
    if total_pct > 100.01:
        warnings.append(f"total traffic_pct ({total_pct}%) exceeds 100%")
    return {
        "valid": len(errors) == 0,
        "ring_count": len(norm),
        "wave_count": len(waves),
        "total_traffic_pct": total_pct,
        "cycle_nodes": cycled,
        "errors": errors,
        "warnings": warnings,
    }


def build_rollout_timeline(rings: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute topological deployment waves, start/end schedule, and critical path."""
    norm, errors = _normalize_rings(rings)
    if errors:
        raise ValueError("Invalid rollout DAG: " + "; ".join(errors))
    waves, cycled = _topo_waves(norm)
    if cycled:
        raise ValueError(f"dependency cycle detected involving: {cycled}")

    by_id = {r["id"]: r for r in norm}
    end_times: dict[str, float] = {}
    schedule: list[dict[str, Any]] = []
    wave_summaries: list[dict[str, Any]] = []

    for w_idx, wave_ids in enumerate(waves):
        w_start = float("inf")
        w_end = 0.0
        w_pct = 0.0
        for rid in wave_ids:
            r = by_id[rid]
            start_m = max((end_times[d] for d in r["depends_on"]), default=0.0)
            dur_m = r["deploy_min"] + r["soak_min"]
            end_m = start_m + dur_m
            end_times[rid] = end_m
            w_start = min(w_start, start_m)
            w_end = max(w_end, end_m)
            w_pct += r["traffic_pct"]
            schedule.append({
                "id": rid,
                "wave": w_idx,
                "region": r["region"],
                "traffic_pct": r["traffic_pct"],
                "start_min": round(start_m, 2),
                "deploy_done_min": round(start_m + r["deploy_min"], 2),
                "soak_done_min": round(end_m, 2),
            })
        wave_summaries.append({
            "wave": w_idx,
            "rings": wave_ids,
            "wave_traffic_pct": round(w_pct, 2),
            "start_min": round(w_start, 2),
            "end_min": round(w_end, 2),
        })

    total_dur = max(end_times.values()) if end_times else 0.0
    return {
        "ring_count": len(norm),
        "wave_count": len(waves),
        "total_duration_min": round(total_dur, 2),
        "waves": wave_summaries,
        "schedule": schedule,
    }


def check_blast_radius(
    rings: list[dict[str, Any]],
    max_first_wave_pct: float = 10.0,
    max_wave_delta_pct: float = 75.0,
) -> dict[str, Any]:
    """Enforce per-wave traffic exposure caps across deployment rings."""
    tl = build_rollout_timeline(rings)
    violations: list[dict[str, Any]] = []
    cum = 0.0
    for w in tl["waves"]:
        w_pct = float(w["wave_traffic_pct"])
        if w["wave"] == 0 and w_pct > max_first_wave_pct:
            violations.append({
                "wave": w["wave"],
                "code": "first_wave_too_wide",
                "wave_traffic_pct": w_pct,
                "cap_pct": max_first_wave_pct,
            })
        if w_pct > max_wave_delta_pct:
            violations.append({
                "wave": w["wave"],
                "code": "wave_exposure_exceeds_cap",
                "wave_traffic_pct": w_pct,
                "cap_pct": max_wave_delta_pct,
            })
        cum += w_pct
    return {
        "safe": len(violations) == 0,
        "max_first_wave_pct": max_first_wave_pct,
        "max_wave_delta_pct": max_wave_delta_pct,
        "cumulative_traffic_pct": round(cum, 2),
        "violations": violations,
    }


def evaluate_auto_halt(
    rings: list[dict[str, Any]],
    ring_id: str,
    metrics: dict[str, Any],
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate observed metrics for a ring and list blocked downstream rings on halt."""
    norm, errors = _normalize_rings(rings)
    if errors:
        raise ValueError("Invalid rollout DAG: " + "; ".join(errors))
    by_id = {r["id"]: r for r in norm}
    if ring_id not in by_id:
        raise ValueError(f"unknown ring_id '{ring_id}'")
    thr = thresholds or {}
    max_err = float(thr.get("max_error_rate", 0.02))
    max_p95 = float(thr.get("max_p95_ms", 500.0))
    max_fail_checks = int(thr.get("max_failed_health_checks", 2))

    reasons: list[str] = []
    if float(metrics.get("error_rate", 0.0)) > max_err:
        reasons.append(f"error_rate {metrics.get('error_rate')} > {max_err}")
    if float(metrics.get("p95_latency_ms", 0.0)) > max_p95:
        reasons.append(f"p95_latency_ms {metrics.get('p95_latency_ms')} > {max_p95}")
    if int(metrics.get("failed_health_checks", 0)) > max_fail_checks:
        reasons.append(f"failed_health_checks {metrics.get('failed_health_checks')} > {max_fail_checks}")

    blocked: list[str] = []
    if reasons:
        children: dict[str, list[str]] = {r["id"]: [] for r in norm}
        for r in norm:
            for d in r["depends_on"]:
                children[d].append(r["id"])
        q: deque[str] = deque(children[ring_id])
        seen: set[str] = set()
        while q:
            cur = q.popleft()
            if cur not in seen:
                seen.add(cur)
                blocked.append(cur)
                q.extend(children[cur])
        blocked.sort()
        action = "halt_and_rollback"
    else:
        action = "proceed"

    return {
        "ring_id": ring_id,
        "action": action,
        "reasons": reasons,
        "blocked_downstream_rings": blocked,
    }


def export_rollout_plan(
    rings: list[dict[str, Any]],
    plan_name: str = "config-rollout",
    max_first_wave_pct: float = 10.0,
    max_wave_delta_pct: float = 75.0,
) -> dict[str, Any]:
    """Export combined rollout timeline, blast-radius check, and Markdown plan."""
    tl = build_rollout_timeline(rings)
    br = check_blast_radius(rings, max_first_wave_pct=max_first_wave_pct, max_wave_delta_pct=max_wave_delta_pct)
    lines = [
        f"# Rollout Plan: {plan_name}",
        "",
        f"- Rings: {tl['ring_count']} | Waves: {tl['wave_count']} | Total Duration: {tl['total_duration_min']} min",
        f"- Blast Radius Check: {'PASS' if br['safe'] else 'FAIL'}",
        "",
        "| Wave | Rings | Traffic % | Start (min) | End (min) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for w in tl["waves"]:
        lines.append(f"| {w['wave']} | {', '.join(w['rings'])} | {w['wave_traffic_pct']}% | {w['start_min']} | {w['end_min']} |")
    return {
        "plan_name": plan_name,
        "timeline": tl,
        "blast_radius": br,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_rollout_dag":
            result = validate_rollout_dag(args["rings"])
        elif tool_name == "build_rollout_timeline":
            result = build_rollout_timeline(args["rings"])
        elif tool_name == "check_blast_radius":
            result = check_blast_radius(
                args["rings"],
                float(args.get("max_first_wave_pct", 10.0)),
                float(args.get("max_wave_delta_pct", 75.0)),
            )
        elif tool_name == "evaluate_auto_halt":
            result = evaluate_auto_halt(
                args["rings"],
                str(args["ring_id"]),
                args["metrics"],
                args.get("thresholds"),
            )
        elif tool_name == "export_rollout_plan":
            result = export_rollout_plan(
                args["rings"],
                str(args.get("plan_name", "config-rollout")),
                float(args.get("max_first_wave_pct", 10.0)),
                float(args.get("max_wave_delta_pct", 75.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-ring config rollout DAG planner")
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
