"""Pure-stdlib distributed wait-for graph deadlock detector and lock-ordering advisor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-saga-deadlock-chk"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_deadlocks",
        "description": "Detect wait-for graph deadlock cycles across concurrent transactions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transactions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transactions"],
        },
    },
    {
        "name": "select_abort_victims",
        "description": "Select lowest-cost victim transactions to abort to break all deadlock cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transactions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["transactions"],
        },
    },
    {
        "name": "check_lock_ordering",
        "description": "Detect inconsistent lock acquisition orders across workflows and propose canonical order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sequences": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["sequences"],
        },
    },
    {
        "name": "simulate_lock_timeline",
        "description": "Replay timestamped lock/unlock events and detect deadlocks dynamically.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "audit_locking_hygiene",
        "description": "Audit active transactions and acquisition sequences for deadlock risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "transactions": {"type": "array", "items": {"type": "object"}},
                "sequences": {"type": "array", "items": {"type": "object"}},
                "lock_timeout_ms": {"type": "number", "minimum": 0},
            },
            "required": ["transactions"],
        },
    },
]


def _build_wait_for(transactions: list[dict[str, Any]]) -> tuple[dict[str, set[str]], dict[str, dict[str, Any]]]:
    if not isinstance(transactions, list):
        raise ValueError("transactions must be a list of objects")
    holders: dict[str, list[str]] = {}
    by_id: dict[str, dict[str, Any]] = {}
    for idx, tx in enumerate(transactions):
        tid = str(tx.get("id") or f"tx_{idx + 1}")
        by_id[tid] = tx
        for res in tx.get("holds", []):
            holders.setdefault(str(res), []).append(tid)

    graph: dict[str, set[str]] = {tid: set() for tid in by_id}
    for tid, tx in by_id.items():
        for res in tx.get("waits_for", []):
            for owner in holders.get(str(res), []):
                if owner != tid:
                    graph[tid].add(owner)
    return (graph, by_id)


def _find_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    seen_canonical: set[tuple[str, ...]] = set()
    cycles: list[list[str]] = []

    def canonical(cyc: list[str]) -> tuple[str, ...]:
        min_i = min(range(len(cyc)), key=lambda i: cyc[i])
        return tuple(cyc[min_i:] + cyc[:min_i])

    for start in sorted(graph.keys()):
        stack: list[tuple[str, list[str]]] = [(start, [start])]
        while stack:
            node, path = stack.pop()
            for nxt in sorted(graph.get(node, set())):
                if nxt == start and len(path) >= 2:
                    c = canonical(path)
                    if c not in seen_canonical:
                        seen_canonical.add(c)
                        cycles.append(list(c))
                elif nxt not in path and nxt > start and len(path) < 12:
                    stack.append((nxt, path + [nxt]))
    cycles.sort()
    return cycles


def detect_deadlocks(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect all wait-for deadlock cycles across concurrent transactions."""
    graph, _ = _build_wait_for(transactions)
    cycles = _find_cycles(graph)
    involved = sorted({tid for c in cycles for tid in c})
    edges = [{"from": u, "to": v} for u in sorted(graph) for v in sorted(graph[u])]
    return {
        "has_deadlock": len(cycles) > 0,
        "cycle_count": len(cycles),
        "cycles": cycles,
        "involved_transactions": involved,
        "wait_for_edges": edges,
    }


def select_abort_victims(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    """Select minimum-cost victim transactions to abort to break every deadlock cycle."""
    graph, by_id = _build_wait_for(transactions)
    cycles = _find_cycles(graph)
    if not cycles:
        return {"has_deadlock": False, "victims": [], "total_abort_cost": 0.0, "cycles_broken": 0}

    def cost_of(tid: str) -> float:
        tx = by_id[tid]
        if "abort_cost" in tx:
            return float(tx["abort_cost"])
        return float(tx.get("progress_pct", 50.0)) + len(tx.get("holds", [])) * 10.0

    remaining = [set(c) for c in cycles]
    victims: list[dict[str, Any]] = []
    total_cost = 0.0

    while remaining:
        freq: dict[str, int] = {}
        for cyc in remaining:
            for tid in cyc:
                freq[tid] = freq.get(tid, 0) + 1
        chosen = min(freq.keys(), key=lambda t: (cost_of(t) / freq[t], cost_of(t), t))
        c_val = cost_of(chosen)
        victims.append({"id": chosen, "abort_cost": round(c_val, 2), "breaks_cycles": freq[chosen]})
        total_cost += c_val
        remaining = [cyc for cyc in remaining if chosen not in cyc]

    return {
        "has_deadlock": True,
        "victim_count": len(victims),
        "victims": victims,
        "total_abort_cost": round(total_cost, 2),
        "cycles_broken": len(cycles),
    }


def check_lock_ordering(sequences: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect inverted lock acquisition orders across workflow sequences."""
    if not isinstance(sequences, list) or not sequences:
        raise ValueError("sequences must be a non-empty list")
    pairs: dict[tuple[str, str], list[str]] = {}
    all_locks: set[str] = set()

    for idx, seq in enumerate(sequences):
        wf = str(seq.get("workflow") or f"wf_{idx + 1}")
        locks = [str(l) for l in seq.get("locks", [])]
        all_locks.update(locks)
        for i in range(len(locks)):
            for j in range(i + 1, len(locks)):
                a, b = locks[i], locks[j]
                if a != b:
                    pairs.setdefault((a, b), []).append(wf)

    conflicts: list[dict[str, Any]] = []
    checked: set[tuple[str, str]] = set()
    for (a, b), wfs in sorted(pairs.items()):
        key = tuple(sorted((a, b)))
        if key in checked:
            continue
        if (b, a) in pairs:
            checked.add(key)
            conflicts.append({
                "lock_a": a,
                "lock_b": b,
                "a_before_b_in": sorted(set(wfs)),
                "b_before_a_in": sorted(set(pairs[(b, a)])),
            })

    canonical_order = sorted(all_locks)
    return {
        "consistent": len(conflicts) == 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "recommended_global_order": canonical_order,
    }


def simulate_lock_timeline(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Replay timestamped lock/unlock events and detect deadlocks dynamically."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    owners: dict[str, str] = {}
    holds: dict[str, set[str]] = {}
    waits: dict[str, set[str]] = {}
    deadlocks: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        op = str(ev.get("op", "lock")).lower()
        tx = str(ev.get("tx", f"tx_{idx}"))
        res = str(ev.get("resource", "r0"))
        holds.setdefault(tx, set())
        waits.setdefault(tx, set())

        if op == "lock":
            if res not in owners or owners[res] == tx:
                owners[res] = tx
                holds[tx].add(res)
                waits[tx].discard(res)
                trace.append({"index": idx, "op": op, "tx": tx, "resource": res, "status": "granted"})
            else:
                waits[tx].add(res)
                trace.append({"index": idx, "op": op, "tx": tx, "resource": res, "status": "waiting", "held_by": owners[res]})
                tx_snap = [{"id": t, "holds": sorted(holds[t]), "waits_for": sorted(waits[t])} for t in sorted(holds)]
                dl = detect_deadlocks(tx_snap)
                if dl["has_deadlock"]:
                    deadlocks.append({"at_index": idx, "cycles": dl["cycles"]})
        elif op == "unlock":
            if owners.get(res) == tx:
                owners.pop(res, None)
                holds[tx].discard(res)
                # Grant to first waiting transaction if any.
                for w_tx in sorted(waits):
                    if res in waits[w_tx]:
                        waits[w_tx].discard(res)
                        owners[res] = w_tx
                        holds[w_tx].add(res)
                        break
            trace.append({"index": idx, "op": op, "tx": tx, "resource": res, "status": "released"})

    return {
        "event_count": len(events),
        "deadlock_detected": len(deadlocks) > 0,
        "deadlock_events": deadlocks,
        "trace": trace,
    }


def audit_locking_hygiene(
    transactions: list[dict[str, Any]],
    sequences: list[dict[str, Any]] | None = None,
    lock_timeout_ms: float = 0.0,
) -> dict[str, Any]:
    """Score locking hygiene across active cycles, ordering, and timeouts."""
    dl = detect_deadlocks(transactions)
    ord_res = check_lock_ordering(sequences) if sequences else None
    score = 100
    findings: list[dict[str, str]] = []
    if dl["has_deadlock"]:
        score -= 40
        findings.append({"severity": "high", "code": "active_deadlock", "message": f"Detected {dl['cycle_count']} deadlock cycle(s)."})
    if ord_res and not ord_res["consistent"]:
        score -= 25
        findings.append({"severity": "high", "code": "inconsistent_lock_order", "message": f"Found {ord_res['conflict_count']} inverted lock pair(s)."})
    if lock_timeout_ms <= 0:
        score -= 15
        findings.append({"severity": "medium", "code": "missing_lock_timeout", "message": "Set lock_timeout_ms to prevent indefinite stalls."})
    score = max(0, score)
    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "deadlocks": dl, "ordering": ord_res, "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "detect_deadlocks":
            result = detect_deadlocks(args["transactions"])
        elif tool_name == "select_abort_victims":
            result = select_abort_victims(args["transactions"])
        elif tool_name == "check_lock_ordering":
            result = check_lock_ordering(args["sequences"])
        elif tool_name == "simulate_lock_timeline":
            result = simulate_lock_timeline(args["events"])
        elif tool_name == "audit_locking_hygiene":
            result = audit_locking_hygiene(
                args["transactions"],
                args.get("sequences"),
                float(args.get("lock_timeout_ms", 0.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Wait-for graph deadlock detector")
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
