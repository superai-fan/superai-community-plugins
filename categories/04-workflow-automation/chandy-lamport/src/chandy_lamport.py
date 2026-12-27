"""Pure-stdlib distributed Chandy-Lamport global-snapshot simulator."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-chandy-lamport"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sim_global_snapshot",
        "description": "Replay send/recv/marker events to capture node and in-transit channel state.",
        "input_schema": {
            "type": "object",
            "required": ["nodes", "initial_balances", "initiator", "events"],
            "properties": {
                "nodes": {"type": "array"},
                "initial_balances": {"type": "object"},
                "initiator": {"type": "string"},
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "verify_consistent_cut",
        "description": "Check whether a distributed cut violates message causality (recv without send).",
        "input_schema": {
            "type": "object",
            "required": ["messages", "cut_sent", "cut_received"],
            "properties": {
                "messages": {"type": "array"},
                "cut_sent": {"type": "array"},
                "cut_received": {"type": "array"},
            },
        },
    },
    {
        "name": "check_token_conservation",
        "description": "Verify captured node balances plus in-transit values equal expected total.",
        "input_schema": {
            "type": "object",
            "required": ["node_states", "in_transit", "expected_total"],
            "properties": {
                "node_states": {"type": "object"},
                "in_transit": {"type": "array"},
                "expected_total": {"type": "number"},
            },
        },
    },
    {
        "name": "check_snapshot_topology",
        "description": "Check whether a directed channel graph is strongly connected for marker completion.",
        "input_schema": {
            "type": "object",
            "required": ["nodes", "channels"],
            "properties": {
                "nodes": {"type": "array"},
                "channels": {"type": "array"},
            },
        },
    },
    {
        "name": "reconstruct_recovery_state",
        "description": "Drain captured in-transit messages into node snapshot states to recover.",
        "input_schema": {
            "type": "object",
            "required": ["node_states", "in_transit"],
            "properties": {
                "node_states": {"type": "object"},
                "in_transit": {"type": "array"},
            },
        },
    },
]


def sim_global_snapshot(args: dict[str, Any]) -> dict[str, Any]:
    """Run Chandy-Lamport snapshot simulation over FIFO send/recv/marker events."""
    raw_nodes = args.get("nodes")
    init_bal = args.get("initial_balances")
    initiator = str(args.get("initiator", ""))
    events = args.get("events")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("nodes must be a non-empty list")
    if not isinstance(init_bal, dict) or not isinstance(events, list):
        raise ValueError("initial_balances must be a mapping and events a list")

    nodes = [str(n) for n in raw_nodes]
    if initiator not in nodes:
        raise ValueError(f"initiator '{initiator}' not found in nodes")

    balances = {n: float(init_bal.get(n, 0.0)) for n in nodes}
    expected_total = sum(balances.values())

    recorded_state: dict[str, float] = {initiator: balances[initiator]}
    recording_channels: dict[tuple[str, str], bool] = {}
    channel_snapshot: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    marker_seen: set[tuple[str, str]] = set()
    in_flight: dict[str, dict[str, Any]] = {}

    for src in nodes:
        if src != initiator:
            recording_channels[(src, initiator)] = True

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        op = str(ev.get("op", "")).lower()
        src = str(ev.get("from", ""))
        dst = str(ev.get("to", ""))
        if op == "send":
            mid = str(ev.get("id", f"m{idx}"))
            amount = float(ev.get("amount", 0.0))
            if src not in balances or dst not in balances:
                raise ValueError(f"events[{idx}] references unknown node")
            balances[src] -= amount
            in_flight[mid] = {"id": mid, "from": src, "to": dst, "amount": amount}
        elif op == "recv":
            mid = str(ev.get("id", ""))
            if mid not in in_flight:
                raise ValueError(f"recv for unknown message '{mid}'")
            msg = in_flight.pop(mid)
            if dst in recorded_state and recording_channels.get((msg["from"], dst), False):
                channel_snapshot[(msg["from"], dst)].append(msg)
            balances[dst] += msg["amount"]
        elif op == "marker":
            if src not in balances or dst not in balances:
                raise ValueError(f"marker references unknown node")
            marker_seen.add((src, dst))
            if dst not in recorded_state:
                recorded_state[dst] = balances[dst]
                recording_channels[(src, dst)] = False
                for peer in nodes:
                    if peer != dst and peer != src:
                        recording_channels[(peer, dst)] = True
            else:
                recording_channels[(src, dst)] = False
        else:
            raise ValueError(f"unsupported op '{op}'")

    # Ensure un-snapped nodes capture final state if no marker reached them.
    unreached = [n for n in nodes if n not in recorded_state]
    captured_msgs = [m for msgs in channel_snapshot.values() for m in msgs]
    node_sum = sum(recorded_state.values())
    transit_sum = sum(m["amount"] for m in captured_msgs)
    total_captured = node_sum + transit_sum

    return {
        "initiator": initiator,
        "complete": len(unreached) == 0,
        "unreached_nodes": unreached,
        "node_snapshot": {k: round(v, 3) for k, v in sorted(recorded_state.items())},
        "channel_snapshot": {f"{s}->{d}": msgs for (s, d), msgs in sorted(channel_snapshot.items()) if msgs},
        "in_transit_count": len(captured_msgs),
        "in_transit_total": round(transit_sum, 3),
        "snapshot_total": round(total_captured, 3),
        "expected_total": round(expected_total, 3),
        "conservation_ok": abs(total_captured - expected_total) < 1e-6 and len(unreached) == 0,
    }


def verify_consistent_cut(args: dict[str, Any]) -> dict[str, Any]:
    """Check whether any message received before the cut was sent after the cut."""
    messages = args.get("messages")
    cut_sent = {str(x) for x in (args.get("cut_sent") or [])}
    cut_recv = {str(x) for x in (args.get("cut_received") or [])}
    if not isinstance(messages, list):
        raise ValueError("messages must be a list")

    violations: list[dict[str, str]] = []
    in_transit: list[str] = []
    for raw in messages:
        mid = str(raw.get("id", ""))
        if mid in cut_recv and mid not in cut_sent:
            violations.append({"id": mid, "issue": "received_before_sent_across_cut"})
        elif mid in cut_sent and mid not in cut_recv:
            in_transit.append(mid)

    return {
        "consistent": len(violations) == 0,
        "violation_count": len(violations),
        "violations": violations,
        "in_transit_ids": sorted(in_transit),
    }


def check_token_conservation(args: dict[str, Any]) -> dict[str, Any]:
    """Verify node snapshot balances plus in-transit amounts equal expected invariant."""
    states = args.get("node_states")
    transit = args.get("in_transit")
    expected = float(args.get("expected_total", 0.0))
    if not isinstance(states, dict) or not isinstance(transit, list):
        raise ValueError("node_states must be a mapping and in_transit a list")

    node_sum = sum(float(v) for v in states.values())
    transit_sum = sum(float(m.get("amount", 0.0)) if isinstance(m, dict) else float(m) for m in transit)
    actual = node_sum + transit_sum
    delta = actual - expected
    return {
        "node_sum": round(node_sum, 4),
        "in_transit_sum": round(transit_sum, 4),
        "actual_total": round(actual, 4),
        "expected_total": round(expected, 4),
        "delta": round(delta, 4),
        "conserved": abs(delta) < 1e-6,
    }


def check_snapshot_topology(args: dict[str, Any]) -> dict[str, Any]:
    """Verify directed channel graph is strongly connected for marker flood completion."""
    raw_nodes = args.get("nodes")
    channels = args.get("channels")
    if not isinstance(raw_nodes, list) or not raw_nodes or not isinstance(channels, list):
        raise ValueError("nodes must be non-empty list and channels a list")
    nodes = [str(n) for n in raw_nodes]
    fwd: dict[str, list[str]] = defaultdict(list)
    rev: dict[str, list[str]] = defaultdict(list)
    for ch in channels:
        src, dst = str(ch["from"]), str(ch["to"])
        fwd[src].append(dst)
        rev[dst].append(src)

    def _reach(start: str, adj: dict[str, list[str]]) -> set[str]:
        vis = {start}
        q = deque([start])
        while q:
            cur = q.popleft()
            for nxt in adj.get(cur, []):
                if nxt not in vis:
                    vis.add(nxt)
                    q.append(nxt)
        return vis

    root = nodes[0]
    fwd_reach = _reach(root, fwd)
    rev_reach = _reach(root, rev)
    node_set = set(nodes)
    strongly_connected = node_set.issubset(fwd_reach) and node_set.issubset(rev_reach)
    unreachable_fwd = sorted(node_set - fwd_reach)
    unreachable_rev = sorted(node_set - rev_reach)
    return {
        "node_count": len(nodes),
        "channel_count": len(channels),
        "strongly_connected": strongly_connected,
        "marker_termination_guaranteed": strongly_connected,
        "unreachable_from_root": unreachable_fwd,
        "cannot_reach_root": unreachable_rev,
    }


def reconstruct_recovery_state(args: dict[str, Any]) -> dict[str, Any]:
    """Replay captured in-transit messages into snapshot node states."""
    states = args.get("node_states")
    transit = args.get("in_transit")
    if not isinstance(states, dict) or not isinstance(transit, list):
        raise ValueError("node_states must be a mapping and in_transit a list")
    recovered = {str(k): float(v) for k, v in states.items()}
    applied = 0
    for msg in transit:
        dst = str(msg.get("to", ""))
        if dst not in recovered:
            raise ValueError(f"in-transit destination '{dst}' not found in node_states")
        recovered[dst] += float(msg.get("amount", 0.0))
        applied += 1
    return {
        "messages_replayed": applied,
        "recovered_states": {k: round(v, 3) for k, v in sorted(recovered.items())},
        "total_after": round(sum(recovered.values()), 3),
    }


_DISPATCH = {
    "sim_global_snapshot": sim_global_snapshot,
    "verify_consistent_cut": verify_consistent_cut,
    "check_token_conservation": check_token_conservation,
    "check_snapshot_topology": check_snapshot_topology,
    "reconstruct_recovery_state": reconstruct_recovery_state,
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
