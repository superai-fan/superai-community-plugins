"""Goal-to-subtask HTN decomposition tree builder (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-task-decomp-tree"
SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_]")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_task_tree",
        "description": "Build and validate an HTN task decomposition tree with effort rollups, cycle/orphan detection, critical path, Markdown outline, and Mermaid graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string"},
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "title": {"type": "string"},
                            "parent_id": {"type": ["string", "null"]},
                            "depends_on": {"type": "array", "items": {"type": "string"}},
                            "effort_hours": {"type": "number", "minimum": 0},
                        },
                        "required": ["id", "title"],
                    },
                },
                "direction": {"type": "string", "enum": ["TD", "LR"]},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "compute_critical_path",
        "description": "Compute earliest/latest start and finish times, slack, and critical path across a task dependency DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "export_tree_diagrams",
        "description": "Export an HTN task list as a Markdown outline and Mermaid flowchart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string"},
                "tasks": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["TD", "LR"]},
            },
            "required": ["tasks"],
        },
    },
]


def _normalize_tasks(raw_tasks: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("tasks must be a non-empty list")
    nodes: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for idx, item in enumerate(raw_tasks):
        if not isinstance(item, dict):
            raise ValueError(f"task at index {idx} must be an object")
        tid = str(item.get("id", "")).strip()
        title = str(item.get("title", "")).strip()
        if not tid or not title:
            raise ValueError(f"task at index {idx} requires non-empty id and title")
        if tid in nodes:
            duplicates.append(tid)
        effort = float(item.get("effort_hours", 1.0))
        if effort < 0:
            raise ValueError(f"effort_hours for task '{tid}' cannot be negative")
        parent_raw = item.get("parent_id")
        parent_id = str(parent_raw).strip() if parent_raw else None
        deps = [str(d).strip() for d in (item.get("depends_on") or []) if str(d).strip()]
        nodes[tid] = {
            "id": tid,
            "title": title,
            "parent_id": parent_id,
            "depends_on": deps,
            "effort_hours": round(effort, 3),
        }
    return nodes, duplicates


def _find_cycles(nodes: dict[str, dict[str, Any]], adj: dict[str, list[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for v in adj.get(u, []):
            if v not in nodes:
                continue
            st = state.get(v, 0)
            if st == 0:
                dfs(v)
            elif st == 1 and v in stack:
                cycles.append(stack[stack.index(v):] + [v])
        stack.pop()
        state[u] = 2

    for nid in nodes:
        if state.get(nid, 0) == 0:
            dfs(nid)
    return cycles


def _compute_cpm(nodes: dict[str, dict[str, Any]], use_ids: set[str] | None = None) -> dict[str, Any]:
    active = {nid: nodes[nid] for nid in nodes if use_ids is None or nid in use_ids}
    succ: dict[str, list[str]] = defaultdict(list)
    preds: dict[str, list[str]] = defaultdict(list)
    indeg: dict[str, int] = {nid: 0 for nid in active}

    for nid, node in active.items():
        for dep in node["depends_on"]:
            if dep in active:
                succ[dep].append(nid)
                preds[nid].append(dep)
                indeg[nid] += 1

    queue = deque(sorted(nid for nid, deg in indeg.items() if deg == 0))
    topo: list[str] = []
    while queue:
        u = queue.popleft()
        topo.append(u)
        for v in succ.get(u, []):
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)

    if len(topo) != len(active):
        return {
            "acyclic": False,
            "critical_path": [],
            "project_duration_hours": None,
            "schedule": {},
        }

    es: dict[str, float] = {}
    ef: dict[str, float] = {}
    for nid in topo:
        earliest = max((ef[p] for p in preds.get(nid, [])), default=0.0)
        es[nid] = round(earliest, 3)
        ef[nid] = round(earliest + active[nid]["effort_hours"], 3)

    total_dur = round(max(ef.values(), default=0.0), 3)
    ls: dict[str, float] = {}
    lf: dict[str, float] = {}
    for nid in reversed(topo):
        latest_finish = min((ls[s] for s in succ.get(nid, [])), default=total_dur)
        lf[nid] = round(latest_finish, 3)
        ls[nid] = round(latest_finish - active[nid]["effort_hours"], 3)

    schedule: dict[str, dict[str, Any]] = {}
    critical_nodes: list[str] = []
    for nid in topo:
        slack = round(ls[nid] - es[nid], 3)
        is_crit = abs(slack) <= 1e-6
        if is_crit:
            critical_nodes.append(nid)
        schedule[nid] = {
            "es": es[nid],
            "ef": ef[nid],
            "ls": ls[nid],
            "lf": lf[nid],
            "slack": slack,
            "critical": is_crit,
        }

    # Reconstruct one longest critical chain
    best_path: list[str] = []
    for nid in topo:
        if schedule[nid]["critical"] and not preds.get(nid):
            path = [nid]
            cur = nid
            while True:
                nxt = [
                    s for s in succ.get(cur, [])
                    if schedule[s]["critical"] and abs(es[s] - ef[cur]) <= 1e-6
                ]
                if not nxt:
                    break
                cur = max(nxt, key=lambda x: ef[x])
                path.append(cur)
            if sum(active[p]["effort_hours"] for p in path) >= sum(active[p]["effort_hours"] for p in best_path):
                best_path = path

    return {
        "acyclic": True,
        "topological_order": topo,
        "project_duration_hours": total_dur,
        "critical_nodes": critical_nodes,
        "critical_path": best_path,
        "schedule": schedule,
    }


def _safe_mermaid_id(raw_id: str) -> str:
    cleaned = SAFE_ID_RE.sub("_", raw_id)
    if not cleaned or cleaned[0].isdigit():
        return f"T_{cleaned}"
    return cleaned


def _render_markdown(
    goal: str,
    roots: list[str],
    nodes: dict[str, dict[str, Any]],
    children: dict[str, list[str]],
    rollups: dict[str, float],
    critical_set: set[str],
) -> str:
    lines = [f"# {goal}"]

    def walk(nid: str, depth: int) -> None:
        node = nodes[nid]
        indent = "  " * depth
        crit_tag = " [CRITICAL]" if nid in critical_set else ""
        deps = f" (deps: {', '.join(node['depends_on'])})" if node["depends_on"] else ""
        lines.append(
            f"{indent}- **{nid}**: {node['title']} ({rollups[nid]:g}h){crit_tag}{deps}"
        )
        for ch in children.get(nid, []):
            walk(ch, depth + 1)

    for root in roots:
        walk(root, 0)
    return "\n".join(lines)


def _render_mermaid(
    nodes: dict[str, dict[str, Any]],
    children: dict[str, list[str]],
    rollups: dict[str, float],
    direction: str = "TD",
) -> str:
    dir_token = "LR" if direction == "LR" else "TD"
    lines = [f"flowchart {dir_token}"]
    id_map = {nid: _safe_mermaid_id(nid) for nid in nodes}
    for nid, node in nodes.items():
        label = f"{nid}: {node['title']} ({rollups[nid]:g}h)".replace('"', "'")
        lines.append(f'    {id_map[nid]}["{label}"]')
    for parent, kids in children.items():
        for ch in kids:
            if parent in id_map and ch in id_map:
                lines.append(f"    {id_map[parent]} --> {id_map[ch]}")
    for nid, node in nodes.items():
        for dep in node["depends_on"]:
            if dep in id_map:
                lines.append(f"    {id_map[dep]} -.-> {id_map[nid]}")
    return "\n".join(lines)


def _build_tree_impl(args: dict[str, Any]) -> dict[str, Any]:
    goal = str(args.get("goal", "Goal Decomposition")).strip() or "Goal Decomposition"
    direction = str(args.get("direction", "TD")).upper()
    if direction not in ("TD", "LR"):
        raise ValueError("direction must be 'TD' or 'LR'")

    nodes, duplicates = _normalize_tasks(args.get("tasks", []))
    children: dict[str, list[str]] = defaultdict(list)
    orphans: list[dict[str, str]] = []
    missing_deps: list[dict[str, str]] = []
    roots: list[str] = []

    parent_adj: dict[str, list[str]] = defaultdict(list)
    dep_adj: dict[str, list[str]] = defaultdict(list)

    for nid, node in nodes.items():
        pid = node["parent_id"]
        if pid is None:
            roots.append(nid)
        elif pid not in nodes:
            orphans.append({"id": nid, "missing_parent": pid})
            roots.append(nid)
        else:
            children[pid].append(nid)
            parent_adj[pid].append(nid)
        for dep in node["depends_on"]:
            if dep not in nodes:
                missing_deps.append({"id": nid, "missing_dependency": dep})
            else:
                dep_adj[dep].append(nid)

    parent_cycles = _find_cycles(nodes, parent_adj)
    dep_cycles = _find_cycles(nodes, dep_adj)

    rollups: dict[str, float] = {}
    visiting: set[str] = set()

    def calc_rollup(nid: str) -> float:
        if nid in rollups:
            return rollups[nid]
        if nid in visiting:
            return nodes[nid]["effort_hours"]
        visiting.add(nid)
        kids = children.get(nid, [])
        if kids:
            total = round(sum(calc_rollup(k) for k in kids), 3)
        else:
            total = nodes[nid]["effort_hours"]
        visiting.discard(nid)
        rollups[nid] = total
        return total

    for nid in nodes:
        calc_rollup(nid)

    leaf_ids = {nid for nid in nodes if not children.get(nid)}
    cpm = _compute_cpm(nodes, use_ids=leaf_ids if leaf_ids else None)
    critical_set = set(cpm.get("critical_nodes") or [])

    md_outline = _render_markdown(goal, roots, nodes, children, rollups, critical_set)
    mermaid_graph = _render_mermaid(nodes, children, rollups, direction=direction)
    total_effort = round(sum(rollups[r] for r in roots), 3)

    return {
        "goal": goal,
        "valid": not duplicates and not orphans and not missing_deps and not parent_cycles and not dep_cycles,
        "task_count": len(nodes),
        "leaf_count": len(leaf_ids),
        "root_ids": roots,
        "total_effort_hours": total_effort,
        "effort_rollups": rollups,
        "duplicate_ids": duplicates,
        "orphans": orphans,
        "missing_dependencies": missing_deps,
        "parent_cycles": parent_cycles,
        "dependency_cycles": dep_cycles,
        "critical_path": cpm,
        "markdown_outline": md_outline,
        "mermaid_graph": mermaid_graph,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call for task-decomp-tree."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "build_task_tree":
            return {"ok": True, "result": _build_tree_impl(args)}
        if tool_name == "compute_critical_path":
            nodes, duplicates = _normalize_tasks(args.get("tasks", []))
            if duplicates:
                raise ValueError(f"duplicate task ids: {duplicates}")
            return {"ok": True, "result": _compute_cpm(nodes)}
        if tool_name == "export_tree_diagrams":
            built = _build_tree_impl(args)
            return {
                "ok": True,
                "result": {
                    "goal": built["goal"],
                    "valid": built["valid"],
                    "markdown_outline": built["markdown_outline"],
                    "mermaid_graph": built["mermaid_graph"],
                },
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Task Decomp Tree MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool")
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
