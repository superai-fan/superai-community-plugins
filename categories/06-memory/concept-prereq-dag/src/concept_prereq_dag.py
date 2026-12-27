"""Learning and memory prerequisite DAG planner and gap diagnostician."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-concept-prereq-dag"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_study_path",
        "description": "Compute minimal topological prerequisite study path, waves, and total hours.",
        "parameters": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array"},
                "mastered_ids": {"type": "array", "default": []},
                "target_ids": {"type": "array", "default": []},
            },
            "required": ["concepts"],
        },
    },
    {
        "name": "find_blocked_concepts",
        "description": "Classify concepts as mastered, ready_now, or blocked with missing prerequisites.",
        "parameters": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array"},
                "mastered_ids": {"type": "array", "default": []},
            },
            "required": ["concepts"],
        },
    },
    {
        "name": "diagnose_knowledge_gaps",
        "description": "Identify root-cause weak concepts ranked by downstream blocked-concept blast radius.",
        "parameters": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array"},
                "scores": {"type": "object"},
                "weak_threshold": {"type": "number", "default": 0.65},
            },
            "required": ["concepts", "scores"],
        },
    },
    {
        "name": "schedule_study_plan",
        "description": "Pack topological study path into daily/weekly hour budgets with completion ETA.",
        "parameters": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array"},
                "mastered_ids": {"type": "array", "default": []},
                "target_ids": {"type": "array", "default": []},
                "hours_per_session": {"type": "number", "default": 4.0},
            },
            "required": ["concepts"],
        },
    },
    {
        "name": "audit_curriculum_dag",
        "description": "Audit curriculum graph for prerequisite cycles, missing refs, depth, and bottlenecks.",
        "parameters": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array"},
            },
            "required": ["concepts"],
        },
    },
]


def _normalize_concepts(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("concepts must be a non-empty list")
    nodes: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"concepts[{idx}] must be an object")
        cid = str(item.get("id", "")).strip()
        if not cid or cid in nodes:
            raise ValueError(f"invalid or duplicate concept id at index {idx}")
        hours = float(item.get("hours", 1.0))
        if hours < 0.0:
            raise ValueError(f"concepts[{idx}].hours must be >= 0")
        prereqs = [str(p).strip() for p in item.get("prereqs", []) if str(p).strip()]
        nodes[cid] = {
            "id": cid,
            "hours": round(hours, 2),
            "difficulty": float(item.get("difficulty", 1.0)),
            "prereqs": list(dict.fromkeys(prereqs)),
        }
    return nodes


def _build_adj(nodes: dict[str, dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, list[str]], list[dict[str, str]]]:
    dependents: dict[str, list[str]] = defaultdict(list)
    valid_prereqs: dict[str, list[str]] = {}
    missing_refs: list[dict[str, str]] = []
    for cid, c in nodes.items():
        vp = []
        for p in c["prereqs"]:
            if p in nodes:
                vp.append(p)
                dependents[p].append(cid)
            else:
                missing_refs.append({"concept_id": cid, "missing_prereq": p})
        valid_prereqs[cid] = vp
    return valid_prereqs, dict(dependents), missing_refs


def _collect_ancestors(target_ids: list[str], valid_prereqs: dict[str, list[str]]) -> set[str]:
    needed: set[str] = set()
    stack = list(target_ids)
    while stack:
        cur = stack.pop()
        if cur in needed or cur not in valid_prereqs:
            continue
        needed.add(cur)
        for p in valid_prereqs[cur]:
            if p not in needed:
                stack.append(p)
    return needed


def _collect_descendants(start_id: str, dependents: dict[str, list[str]]) -> set[str]:
    seen: set[str] = set()
    stack = list(dependents.get(start_id, []))
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for nxt in dependents.get(cur, []):
            if nxt not in seen:
                stack.append(nxt)
    return seen


def _topo_waves(subset: set[str], valid_prereqs: dict[str, list[str]], dependents: dict[str, list[str]]) -> tuple[bool, list[list[str]]]:
    indeg = {cid: sum(1 for p in valid_prereqs[cid] if p in subset) for cid in subset}
    ready = sorted(cid for cid, d in indeg.items() if d == 0)
    waves: list[list[str]] = []
    visited = 0
    while ready:
        waves.append(ready)
        visited += len(ready)
        nxt_ready = []
        for u in ready:
            for v in dependents.get(u, []):
                if v in indeg:
                    indeg[v] -= 1
                    if indeg[v] == 0:
                        nxt_ready.append(v)
        ready = sorted(nxt_ready)
    return (visited == len(subset)), waves


def _plan_path_core(nodes: dict[str, dict[str, Any]], mastered: set[str], targets: list[str]) -> dict[str, Any]:
    valid_prereqs, dependents, _ = _build_adj(nodes)
    for t in targets:
        if t not in nodes:
            raise ValueError(f"unknown target concept: {t}")
    scope = _collect_ancestors(targets, valid_prereqs) if targets else set(nodes.keys())
    pending = scope - mastered
    is_dag, waves = _topo_waves(pending, valid_prereqs, dependents)
    if not is_dag:
        raise ValueError("prerequisite graph contains a cycle within target scope")
    ordered = [cid for wave in waves for cid in wave]
    total_hours = round(sum(nodes[cid]["hours"] for cid in ordered), 2)
    return {
        "target_count": len(targets) if targets else len(nodes),
        "already_mastered_in_scope": len(scope & mastered),
        "remaining_count": len(ordered),
        "total_hours": total_hours,
        "wave_count": len(waves),
        "waves": waves,
        "ordered_ids": ordered,
        "steps": [
            {"id": cid, "hours": nodes[cid]["hours"], "prereqs": valid_prereqs[cid]}
            for cid in ordered
        ],
    }


def _tool_plan_study_path(args: dict[str, Any]) -> dict[str, Any]:
    nodes = _normalize_concepts(args.get("concepts"))
    mastered = {str(x).strip() for x in args.get("mastered_ids", [])}
    targets = [str(x).strip() for x in args.get("target_ids", []) if str(x).strip()]
    return _plan_path_core(nodes, mastered, targets)


def _tool_find_blocked_concepts(args: dict[str, Any]) -> dict[str, Any]:
    nodes = _normalize_concepts(args.get("concepts"))
    mastered = {str(x).strip() for x in args.get("mastered_ids", [])}
    valid_prereqs, _, _ = _build_adj(nodes)

    ready: list[str] = []
    blocked: list[dict[str, Any]] = []
    done: list[str] = []
    for cid in sorted(nodes.keys()):
        if cid in mastered:
            done.append(cid)
            continue
        direct_missing = [p for p in valid_prereqs[cid] if p not in mastered]
        if not direct_missing:
            ready.append(cid)
        else:
            all_anc = _collect_ancestors([cid], valid_prereqs) - {cid} - mastered
            blocked.append({
                "id": cid,
                "missing_direct": sorted(direct_missing),
                "missing_total_count": len(all_anc),
            })
    return {
        "mastered": done,
        "ready_now": ready,
        "blocked": blocked,
        "ready_count": len(ready),
        "blocked_count": len(blocked),
    }


def _tool_diagnose_knowledge_gaps(args: dict[str, Any]) -> dict[str, Any]:
    nodes = _normalize_concepts(args.get("concepts"))
    scores_raw = args.get("scores")
    if not isinstance(scores_raw, dict):
        raise ValueError("scores must be an object mapping concept_id -> numeric score")
    threshold = float(args.get("weak_threshold", 0.65))
    valid_prereqs, dependents, _ = _build_adj(nodes)

    weak_ids = {cid for cid in nodes if float(scores_raw.get(cid, 0.0)) < threshold}
    gaps = []
    for cid in sorted(weak_ids):
        weak_prereqs = [p for p in valid_prereqs[cid] if p in weak_ids]
        downstream = _collect_descendants(cid, dependents)
        gaps.append({
            "concept_id": cid,
            "score": round(float(scores_raw.get(cid, 0.0)), 4),
            "is_root_cause": len(weak_prereqs) == 0,
            "weak_prereqs": sorted(weak_prereqs),
            "downstream_impact_count": len(downstream),
            "downstream_ids": sorted(downstream),
        })
    gaps.sort(key=lambda g: (0 if g["is_root_cause"] else 1, -g["downstream_impact_count"], g["score"], g["concept_id"]))
    return {
        "weak_threshold": threshold,
        "weak_count": len(gaps),
        "root_cause_ids": [g["concept_id"] for g in gaps if g["is_root_cause"]],
        "gaps": gaps,
    }


def _tool_schedule_study_plan(args: dict[str, Any]) -> dict[str, Any]:
    nodes = _normalize_concepts(args.get("concepts"))
    mastered = {str(x).strip() for x in args.get("mastered_ids", [])}
    targets = [str(x).strip() for x in args.get("target_ids", []) if str(x).strip()]
    cap = float(args.get("hours_per_session", 4.0))
    if cap <= 0.0:
        raise ValueError("hours_per_session must be positive")
    plan = _plan_path_core(nodes, mastered, targets)

    sessions: list[dict[str, Any]] = []
    cur_items: list[dict[str, Any]] = []
    cur_hours = 0.0
    for step in plan["steps"]:
        h = step["hours"]
        if cur_items and cur_hours + h > cap:
            sessions.append({"session": len(sessions) + 1, "hours": round(cur_hours, 2), "concepts": cur_items})
            cur_items = []
            cur_hours = 0.0
        cur_items.append({"id": step["id"], "hours": h})
        cur_hours += h
    if cur_items:
        sessions.append({"session": len(sessions) + 1, "hours": round(cur_hours, 2), "concepts": cur_items})
    return {
        "hours_per_session": cap,
        "total_hours": plan["total_hours"],
        "session_count": len(sessions),
        "sessions": sessions,
    }


def _tool_audit_curriculum_dag(args: dict[str, Any]) -> dict[str, Any]:
    nodes = _normalize_concepts(args.get("concepts"))
    valid_prereqs, dependents, missing_refs = _build_adj(nodes)
    is_dag, waves = _topo_waves(set(nodes.keys()), valid_prereqs, dependents)
    bottlenecks = [
        {"id": cid, "unlocks_count": len(deps)}
        for cid, deps in sorted(dependents.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        if len(deps) >= 2
    ]
    penalty = (40 if not is_dag else 0) + min(40, len(missing_refs) * 15)
    health = max(0, 100 - penalty)
    return {
        "concept_count": len(nodes),
        "is_dag": is_dag,
        "max_depth": len(waves) if is_dag else None,
        "total_hours": round(sum(c["hours"] for c in nodes.values()), 2),
        "missing_prereq_refs": missing_refs,
        "bottlenecks": bottlenecks,
        "health_score": health,
    }


_HANDLERS = {
    "plan_study_path": _tool_plan_study_path,
    "find_blocked_concepts": _tool_find_blocked_concepts,
    "diagnose_knowledge_gaps": _tool_diagnose_knowledge_gaps,
    "schedule_study_plan": _tool_schedule_study_plan,
    "audit_curriculum_dag": _tool_audit_curriculum_dag,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Concept Prerequisite DAG Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
