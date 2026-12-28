"""Pure Python 3.12 stdlib RPG quest DAG validator, soft-lock detector, and Mermaid exporter."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-quest-graph-lint"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_quest_dag",
        "description": "Validate quest DAGs for duplicate IDs, missing prerequisites, cycles, and unreachable endings.",
        "inputSchema": {
            "type": "object",
            "required": ["quests"],
            "properties": {
                "quests": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of quests with id, title, prereqs, is_ending, type, xp, minutes, requires_items, rewards_items.",
                },
            },
        },
    },
    {
        "name": "check_item_softlocks",
        "description": "Simulate progressive quest unlocks from starting_items to find item soft-locks and unused key items.",
        "inputSchema": {
            "type": "object",
            "required": ["quests"],
            "properties": {
                "quests": {"type": "array", "items": {"type": "object"}},
                "starting_items": {"type": "array", "items": {"type": "string"}, "default": []},
            },
        },
    },
    {
        "name": "analyze_pacing",
        "description": "Compute critical-path duration, XP per depth tier, side-quest ratio, and bottleneck quests.",
        "inputSchema": {
            "type": "object",
            "required": ["quests"],
            "properties": {
                "quests": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "export_mermaid",
        "description": "Export quest dependency graph as a Mermaid flowchart with main/side/ending node styling.",
        "inputSchema": {
            "type": "object",
            "required": ["quests"],
            "properties": {
                "quests": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["LR", "TD"], "default": "LR"},
                "show_items": {"type": "boolean", "default": True},
            },
        },
    },
]


def _normalize_quests(quests: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if not isinstance(quests, list) or not quests:
        raise ValueError("quests must be a non-empty list of quest objects.")
    by_id: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for raw in quests:
        if not isinstance(raw, dict) or not raw.get("id"):
            raise ValueError("Each quest must be a dict with a non-empty 'id' field.")
        qid = str(raw["id"]).strip()
        if qid in by_id:
            duplicates.append(qid)
            continue
        by_id[qid] = {
            "id": qid,
            "title": str(raw.get("title") or qid),
            "type": str(raw.get("type") or "main").lower(),
            "prereqs": [str(p).strip() for p in (raw.get("prereqs") or [])],
            "any_prereqs": [str(p).strip() for p in (raw.get("any_prereqs") or [])],
            "is_ending": bool(raw.get("is_ending", False)),
            "requires_items": [str(x).strip() for x in (raw.get("requires_items") or [])],
            "rewards_items": [str(x).strip() for x in (raw.get("rewards_items") or [])],
            "xp": int(raw.get("xp", 100) or 0),
            "minutes": float(raw.get("minutes", 15.0) or 0.0),
        }
    return by_id, duplicates


def _build_adj(by_id: dict[str, dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, list[str]], list[dict[str, str]]]:
    outgoing: dict[str, list[str]] = {qid: [] for qid in by_id}
    incoming: dict[str, list[str]] = {qid: [] for qid in by_id}
    missing: list[dict[str, str]] = []
    for qid, q in by_id.items():
        for pre in q["prereqs"] + q["any_prereqs"]:
            if pre not in by_id:
                missing.append({"quest": qid, "missing_prereq": pre})
            else:
                outgoing[pre].append(qid)
                incoming[qid].append(pre)
    return outgoing, incoming, missing


def _find_cycles(by_id: dict[str, dict[str, Any]], outgoing: dict[str, list[str]]) -> list[list[str]]:
    state: dict[str, int] = {qid: 0 for qid in by_id}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_keys: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in outgoing[node]:
            if state[nxt] == 1:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                core = tuple(sorted(stack[idx:]))
                if core not in seen_keys:
                    seen_keys.add(core)
                    cycles.append(cyc)
            elif state[nxt] == 0:
                dfs(nxt)
        stack.pop()
        state[node] = 2

    for qid in sorted(by_id):
        if state[qid] == 0:
            dfs(qid)
    return cycles


def _topological_order(by_id: dict[str, dict[str, Any]], outgoing: dict[str, list[str]], incoming: dict[str, list[str]]) -> list[str]:
    indeg = {qid: len(set(incoming[qid])) for qid in by_id}
    q = deque(sorted(qid for qid, d in indeg.items() if d == 0))
    order: list[str] = []
    while q:
        cur = q.popleft()
        order.append(cur)
        for nxt in sorted(set(outgoing[cur])):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    return order


def audit_quest_dag(quests: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate quest dependency graph integrity, cycles, and ending reachability."""
    by_id, duplicates = _normalize_quests(quests)
    outgoing, incoming, missing = _build_adj(by_id)
    cycles = _find_cycles(by_id, outgoing)
    roots = sorted(qid for qid, q in by_id.items() if not q["prereqs"] and not q["any_prereqs"])
    endings = sorted(qid for qid, q in by_id.items() if q["is_ending"])

    # BFS reachability respecting prereqs (all) and any_prereqs (at least one)
    unlocked: set[str] = set(roots)
    changed = True
    while changed:
        changed = False
        for qid, q in by_id.items():
            if qid in unlocked:
                continue
            all_ok = all(p in unlocked for p in q["prereqs"])
            any_ok = (not q["any_prereqs"]) or any(p in unlocked for p in q["any_prereqs"])
            if (q["prereqs"] or q["any_prereqs"]) and all_ok and any_ok:
                unlocked.add(qid)
                changed = True

    unreachable = sorted(set(by_id) - unlocked)
    unreachable_endings = sorted(e for e in endings if e not in unlocked)
    dead_ends = sorted(
        qid for qid in by_id
        if not outgoing[qid] and not by_id[qid]["is_ending"] and by_id[qid]["type"] != "side"
    )
    topo = _topological_order(by_id, outgoing, incoming) if not cycles else []
    valid = not (duplicates or missing or cycles or unreachable_endings)
    return {
        "valid": valid,
        "quest_count": len(by_id),
        "roots": roots,
        "endings": endings,
        "reachable_count": len(unlocked),
        "duplicates": duplicates,
        "missing_prereqs": missing,
        "cycles": cycles,
        "unreachable_quests": unreachable,
        "unreachable_endings": unreachable_endings,
        "non_ending_main_dead_ends": dead_ends,
        "topological_order": topo,
    }


def check_item_softlocks(
    quests: list[dict[str, Any]],
    starting_items: list[str] | None = None,
) -> dict[str, Any]:
    """Simulate progressive quest and item unlocks to spot soft-locks and orphan items."""
    by_id, _ = _normalize_quests(quests)
    inventory: set[str] = {str(x).strip() for x in (starting_items or [])}
    completed: set[str] = set()
    unlock_waves: list[list[str]] = []

    while True:
        wave: list[str] = []
        for qid in sorted(by_id):
            if qid in completed:
                continue
            q = by_id[qid]
            all_ok = all(p in completed for p in q["prereqs"])
            any_ok = (not q["any_prereqs"]) or any(p in completed for p in q["any_prereqs"])
            items_ok = all(it in inventory for it in q["requires_items"])
            if all_ok and any_ok and items_ok:
                wave.append(qid)
        if not wave:
            break
        unlock_waves.append(wave)
        for qid in wave:
            completed.add(qid)
            inventory.update(by_id[qid]["rewards_items"])

    locked_quests = []
    for qid in sorted(set(by_id) - completed):
        q = by_id[qid]
        locked_quests.append({
            "quest": qid,
            "missing_prereqs": [p for p in q["prereqs"] if p not in completed],
            "missing_items": [it for it in q["requires_items"] if it not in inventory],
        })

    all_required_items = {it for q in by_id.values() for it in q["requires_items"]}
    all_rewarded_items = {it for q in by_id.values() for it in q["rewards_items"]}
    unused_items = sorted(all_rewarded_items - all_required_items)
    unobtainable_items = sorted(all_required_items - inventory)
    return {
        "softlock_free": len(locked_quests) == 0,
        "completed_count": len(completed),
        "total_quests": len(by_id),
        "unlock_waves": unlock_waves,
        "locked_quests": locked_quests,
        "unobtainable_items": unobtainable_items,
        "unused_reward_items": unused_items,
        "final_inventory": sorted(inventory),
    }


def analyze_pacing(quests: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze critical-path duration, depth-tier XP curve, side ratio, and bottlenecks."""
    by_id, _ = _normalize_quests(quests)
    outgoing, incoming, _ = _build_adj(by_id)
    cycles = _find_cycles(by_id, outgoing)
    if cycles:
        return {
            "error": "Cannot compute critical path while cycles exist.",
            "cycles": cycles,
            "quest_count": len(by_id),
        }
    topo = _topological_order(by_id, outgoing, incoming)
    depth: dict[str, int] = {}
    dist_min: dict[str, float] = {}
    parent: dict[str, str | None] = {}
    for qid in topo:
        preds = list(set(incoming[qid]))
        if not preds:
            depth[qid] = 0
            dist_min[qid] = by_id[qid]["minutes"]
            parent[qid] = None
        else:
            depth[qid] = max(depth[p] for p in preds) + 1
            best_p = max(preds, key=lambda p: dist_min[p])
            dist_min[qid] = dist_min[best_p] + by_id[qid]["minutes"]
            parent[qid] = best_p

    end_node = max(topo, key=lambda qid: dist_min[qid])
    critical_path: list[str] = []
    cur: str | None = end_node
    while cur is not None:
        critical_path.append(cur)
        cur = parent[cur]
    critical_path.reverse()

    tier_summary: dict[int, dict[str, Any]] = defaultdict(lambda: {"count": 0, "xp": 0, "minutes": 0.0})
    for qid, q in by_id.items():
        t = tier_summary[depth[qid]]
        t["count"] += 1
        t["xp"] += q["xp"]
        t["minutes"] = round(t["minutes"] + q["minutes"], 2)

    side_count = sum(1 for q in by_id.values() if q["type"] == "side")
    total_xp = sum(q["xp"] for q in by_id.values())
    total_minutes = round(sum(q["minutes"] for q in by_id.values()), 2)
    bottlenecks = [
        {"quest": qid, "unlocks_count": len(set(outgoing[qid]))}
        for qid in sorted(by_id)
        if len(set(outgoing[qid])) >= 3
    ]
    return {
        "quest_count": len(by_id),
        "max_depth": max(depth.values()) if depth else 0,
        "critical_path": critical_path,
        "critical_path_minutes": round(dist_min[end_node], 2),
        "total_minutes": total_minutes,
        "total_xp": total_xp,
        "side_quest_ratio": round(side_count / len(by_id), 4),
        "bottlenecks": bottlenecks,
        "tiers": [{"depth": d, **tier_summary[d]} for d in sorted(tier_summary)],
    }


def _safe_id(qid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", qid)


def _safe_label(text: str) -> str:
    return text.replace('"', "'").replace("[", "(").replace("]", ")")


def export_mermaid(
    quests: list[dict[str, Any]],
    direction: str = "LR",
    show_items: bool = True,
) -> dict[str, Any]:
    """Export a quest graph as a Mermaid flowchart string."""
    if direction not in {"LR", "TD"}:
        raise ValueError("direction must be 'LR' or 'TD'.")
    by_id, _ = _normalize_quests(quests)
    lines = [f"flowchart {direction}"]
    for qid, q in sorted(by_id.items()):
        sid = _safe_id(qid)
        label = _safe_label(f"{qid}: {q['title']}")
        if q["is_ending"]:
            lines.append(f'    {sid}(["{label}"])')
        elif q["type"] == "side":
            lines.append(f'    {sid}("{label}")')
        else:
            lines.append(f'    {sid}["{label}"]')
    for qid, q in sorted(by_id.items()):
        sid = _safe_id(qid)
        for pre in q["prereqs"]:
            if pre in by_id:
                if show_items and q["requires_items"]:
                    item_lbl = _safe_label(",".join(q["requires_items"]))
                    lines.append(f'    {_safe_id(pre)} -->|"{item_lbl}"| {sid}')
                else:
                    lines.append(f"    {_safe_id(pre)} --> {sid}")
        for pre in q["any_prereqs"]:
            if pre in by_id:
                lines.append(f"    {_safe_id(pre)} -.->|any| {sid}")
    return {
        "direction": direction,
        "node_count": len(by_id),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "audit_quest_dag":
        return audit_quest_dag(**args)
    if name == "check_item_softlocks":
        return check_item_softlocks(**args)
    if name == "analyze_pacing":
        return analyze_pacing(**args)
    if name == "export_mermaid":
        return export_mermaid(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="RPG Quest Dependency & Branching Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
