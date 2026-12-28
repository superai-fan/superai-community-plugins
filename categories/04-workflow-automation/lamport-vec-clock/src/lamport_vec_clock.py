"""Pure-stdlib Lamport and Vector-Clock causality analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-lamport-vec-clock"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_lamport_clocks",
        "description": "Compute Lamport scalar logical timestamps for a distributed event log.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "assign_vector_clocks",
        "description": "Compute exact Vector Clocks and happens-before edges across nodes.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "compare_vector_clocks",
        "description": "Compare two vector clocks as before, after, equal, or concurrent.",
        "input_schema": {
            "type": "object",
            "required": ["left", "right"],
            "properties": {
                "left": {"type": "object"},
                "right": {"type": "object"},
            },
        },
    },
    {
        "name": "find_concurrent_pairs",
        "description": "Find all concurrent event pairs and flag shared-key conflicts.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "check_causal_gaps",
        "description": "Detect receive events pointing to missing or future send events.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
            },
        },
    },
]


def _validate_events(raw_events: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_events, list) or not raw_events:
        raise ValueError("events must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(raw_events):
        if not isinstance(raw, dict) or not raw.get("id") or not raw.get("node"):
            raise ValueError(f"events[{idx}] requires non-empty 'id' and 'node'")
        eid = str(raw["id"])
        if eid in seen_ids:
            raise ValueError(f"duplicate event id: {eid}")
        seen_ids.add(eid)
        kind = str(raw.get("type", "local")).lower()
        if kind not in {"local", "send", "recv"}:
            raise ValueError(f"events[{idx}].type must be local, send, or recv")
        out.append(
            {
                "id": eid,
                "node": str(raw["node"]),
                "type": kind,
                "from_event": str(raw["from_event"]) if raw.get("from_event") is not None else None,
                "key": str(raw["key"]) if raw.get("key") is not None else None,
            }
        )
    return out


def _vc_relation(left: dict[str, int], right: dict[str, int]) -> str:
    keys = set(left.keys()) | set(right.keys())
    l_less = False
    r_less = False
    for k in keys:
        lv = int(left.get(k, 0))
        rv = int(right.get(k, 0))
        if lv < rv:
            l_less = True
        elif lv > rv:
            r_less = True
    if not l_less and not r_less:
        return "equal"
    if l_less and not r_less:
        return "before"
    if r_less and not l_less:
        return "after"
    return "concurrent"


def compare_vector_clocks(args: dict[str, Any]) -> dict[str, Any]:
    """Classify the partial-order relation between two vector clock dicts."""
    left = args.get("left")
    right = args.get("right")
    if not isinstance(left, dict) or not isinstance(right, dict):
        raise ValueError("left and right must be mappings")
    norm_l = {str(k): int(v) for k, v in left.items()}
    norm_r = {str(k): int(v) for k, v in right.items()}
    rel = _vc_relation(norm_l, norm_r)
    return {
        "relation": rel,
        "concurrent": rel == "concurrent",
        "left": norm_l,
        "right": norm_r,
    }


def assign_lamport_clocks(args: dict[str, Any]) -> dict[str, Any]:
    """Assign scalar Lamport timestamps across node-local, send, and recv events."""
    events = _validate_events(args.get("events"))
    node_clock: dict[str, int] = {}
    event_ts: dict[str, int] = {}
    annotated: list[dict[str, Any]] = []

    for ev in events:
        node = ev["node"]
        cur = node_clock.get(node, 0)
        if ev["type"] == "recv" and ev["from_event"] is not None:
            if ev["from_event"] not in event_ts:
                raise ValueError(f"recv event '{ev['id']}' references unseen send '{ev['from_event']}'")
            cur = max(cur, event_ts[ev["from_event"]])
        cur += 1
        node_clock[node] = cur
        event_ts[ev["id"]] = cur
        annotated.append({**ev, "lamport_ts": cur})

    total_order = [e["id"] for e in sorted(annotated, key=lambda x: (x["lamport_ts"], x["node"], x["id"]))]
    return {"events": annotated, "total_order": total_order, "max_clock": max(event_ts.values(), default=0)}


def assign_vector_clocks(args: dict[str, Any]) -> dict[str, Any]:
    """Compute exact Vector Clocks and happens-before edges."""
    events = _validate_events(args.get("events"))
    nodes = sorted({e["node"] for e in events})
    node_vc: dict[str, dict[str, int]] = {n: {x: 0 for x in nodes} for n in nodes}
    last_on_node: dict[str, str] = {}
    event_vc: dict[str, dict[str, int]] = {}
    edges: list[dict[str, str]] = []
    annotated: list[dict[str, Any]] = []

    for ev in events:
        node = ev["node"]
        vc = dict(node_vc[node])
        if node in last_on_node:
            edges.append({"from": last_on_node[node], "to": ev["id"], "kind": "program_order"})
        if ev["type"] == "recv" and ev["from_event"] is not None:
            src_id = ev["from_event"]
            if src_id not in event_vc:
                raise ValueError(f"recv event '{ev['id']}' references unseen send '{src_id}'")
            src_vc = event_vc[src_id]
            for k in nodes:
                vc[k] = max(vc[k], src_vc[k])
            edges.append({"from": src_id, "to": ev["id"], "kind": "message_order"})
        vc[node] += 1
        node_vc[node] = vc
        event_vc[ev["id"]] = dict(vc)
        last_on_node[node] = ev["id"]
        annotated.append({**ev, "vector_clock": dict(vc)})

    return {"nodes": nodes, "events": annotated, "happens_before_edges": edges}


def find_concurrent_pairs(args: dict[str, Any]) -> dict[str, Any]:
    """List all concurrent event pairs and highlight shared-key conflicts."""
    vc_res = assign_vector_clocks(args)
    evs = vc_res["events"]
    concurrent_pairs: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for i in range(len(evs)):
        for j in range(i + 1, len(evs)):
            left_ev = evs[i]
            right_ev = evs[j]
            if _vc_relation(left_ev["vector_clock"], right_ev["vector_clock"]) == "concurrent":
                pair = {"first": left_ev["id"], "second": right_ev["id"], "nodes": [left_ev["node"], right_ev["node"]]}
                concurrent_pairs.append(pair)
                if left_ev["key"] is not None and left_ev["key"] == right_ev["key"]:
                    conflicts.append({**pair, "shared_key": left_ev["key"]})

    return {
        "concurrent_count": len(concurrent_pairs),
        "conflict_count": len(conflicts),
        "concurrent_pairs": concurrent_pairs,
        "conflicts": conflicts,
    }


def check_causal_gaps(args: dict[str, Any]) -> dict[str, Any]:
    """Detect missing/out-of-order recv dependencies without aborting."""
    events = _validate_events(args.get("events"))
    all_ids = {e["id"] for e in events}
    seen_so_far: set[str] = set()
    dangling: list[dict[str, str]] = []
    out_of_order: list[dict[str, str]] = []

    for ev in events:
        if ev["type"] == "recv":
            src = ev["from_event"]
            if src is None:
                dangling.append({"event": ev["id"], "reason": "missing_from_event"})
            elif src not in all_ids:
                dangling.append({"event": ev["id"], "from_event": src, "reason": "unknown_send_event"})
            elif src not in seen_so_far:
                out_of_order.append({"event": ev["id"], "from_event": src, "reason": "recv_before_send_in_log"})
        seen_so_far.add(ev["id"])

    clean = not dangling and not out_of_order
    return {
        "event_count": len(events),
        "causal_ok": clean,
        "dangling_count": len(dangling),
        "out_of_order_count": len(out_of_order),
        "dangling_receives": dangling,
        "out_of_order_receives": out_of_order,
    }


_DISPATCH = {
    "assign_lamport_clocks": assign_lamport_clocks,
    "assign_vector_clocks": assign_vector_clocks,
    "compare_vector_clocks": compare_vector_clocks,
    "find_concurrent_pairs": find_concurrent_pairs,
    "check_causal_gaps": check_causal_gaps,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
