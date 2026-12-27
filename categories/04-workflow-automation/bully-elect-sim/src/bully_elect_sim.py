"""Pure-stdlib Bully and Chang-Roberts Ring leader-election simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-bully-elect-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sim_bully_election",
        "description": "Simulate Bully leader election messages, rounds, and elected coordinator.",
        "input_schema": {
            "type": "object",
            "required": ["node_ids", "initiator"],
            "properties": {
                "node_ids": {"type": "array"},
                "initiator": {"type": "integer"},
                "crashed": {"type": "array"},
            },
        },
    },
    {
        "name": "sim_ring_election",
        "description": "Simulate Chang-Roberts Ring token-passing leader election.",
        "input_schema": {
            "type": "object",
            "required": ["node_ids", "initiator"],
            "properties": {
                "node_ids": {"type": "array"},
                "initiator": {"type": "integer"},
                "crashed": {"type": "array"},
            },
        },
    },
    {
        "name": "compare_election_algos",
        "description": "Compare Bully and Chang-Roberts Ring on message overhead and rounds.",
        "input_schema": {
            "type": "object",
            "required": ["node_ids", "initiator"],
            "properties": {
                "node_ids": {"type": "array"},
                "initiator": {"type": "integer"},
                "crashed": {"type": "array"},
            },
        },
    },
    {
        "name": "sim_crash_recovery",
        "description": "Simulate leader crash triggering re-election followed by node rejoin.",
        "input_schema": {
            "type": "object",
            "required": ["node_ids", "failed_leader"],
            "properties": {
                "node_ids": {"type": "array"},
                "failed_leader": {"type": "integer"},
                "detector": {"type": "integer"},
                "rejoin_node": {"type": "integer"},
                "algorithm": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_election_config",
        "description": "Audit leader-election cluster size and protocol hygiene.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "config": {"type": "object"},
            },
        },
    },
]


def _validate_cluster(args: dict[str, Any]) -> tuple[list[int], int, list[int]]:
    raw_ids = args.get("node_ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ValueError("node_ids must be a non-empty list")
    node_ids = [int(x) for x in raw_ids]
    if len(set(node_ids)) != len(node_ids):
        raise ValueError("node_ids must be unique integers")
    crashed = {int(x) for x in (args.get("crashed") or [])}
    alive = [nid for nid in node_ids if nid not in crashed]
    if not alive:
        raise ValueError("at least one alive node is required")
    initiator = int(args.get("initiator", alive[0]))
    if initiator not in alive:
        raise ValueError(f"initiator {initiator} is not alive")
    return node_ids, initiator, alive


def sim_bully_election(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate Bully algorithm election messages, waves, and winner."""
    node_ids, initiator, alive = _validate_cluster(args)
    alive_set = set(alive)
    election_msgs = 0
    ok_msgs = 0
    rounds = 0
    active_starters = [initiator]
    seen_starters: set[int] = set()
    trace: list[dict[str, Any]] = []
    leader = initiator

    while active_starters:
        rounds += 1
        next_starters: set[int] = set()
        for starter in sorted(active_starters):
            if starter in seen_starters:
                continue
            seen_starters.add(starter)
            higher_alive = [nid for nid in alive if nid > starter]
            election_msgs += len(higher_alive)
            ok_msgs += len(higher_alive)
            trace.append({"round": rounds, "sender": starter, "election_to": sorted(higher_alive), "ok_from": sorted(higher_alive)})
            if not higher_alive:
                leader = starter
            else:
                next_starters.update(higher_alive)
        active_starters = sorted(next_starters - seen_starters)

    coordinator_msgs = sum(1 for nid in alive_set if nid != leader)
    total_msgs = election_msgs + ok_msgs + coordinator_msgs
    return {
        "algorithm": "bully",
        "leader": leader,
        "rounds": rounds,
        "election_messages": election_msgs,
        "ok_messages": ok_msgs,
        "coordinator_messages": coordinator_msgs,
        "total_messages": total_msgs,
        "alive_count": len(alive),
        "trace": trace,
    }


def sim_ring_election(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate Chang-Roberts clockwise ring leader election."""
    node_ids, initiator, alive = _validate_cluster(args)
    # Preserve logical ring order from input node_ids skipping crashed nodes.
    ring = [nid for nid in node_ids if nid in set(alive)]
    n = len(ring)
    if n == 1:
        return {
            "algorithm": "chang_roberts_ring",
            "leader": ring[0],
            "rounds": 0,
            "election_messages": 0,
            "coordinator_messages": 0,
            "total_messages": 0,
            "alive_count": 1,
            "ring_order": ring,
        }

    start_idx = ring.index(initiator)
    token = initiator
    election_msgs = 0
    leader = initiator
    for step in range(1, n + 1):
        nxt = ring[(start_idx + step) % n]
        election_msgs += 1
        if nxt > token:
            token = nxt
        elif nxt == token:
            leader = token
            break

    # If initiator wasn't highest, token completes one extra full lap around winner.
    if token != initiator:
        election_msgs += n
        leader = token

    coordinator_msgs = n
    return {
        "algorithm": "chang_roberts_ring",
        "leader": leader,
        "rounds": election_msgs + coordinator_msgs,
        "election_messages": election_msgs,
        "coordinator_messages": coordinator_msgs,
        "total_messages": election_msgs + coordinator_msgs,
        "alive_count": n,
        "ring_order": ring,
    }


def compare_election_algos(args: dict[str, Any]) -> dict[str, Any]:
    """Compare Bully and Chang-Roberts Ring on exact message count and leader parity."""
    bully = sim_bully_election(args)
    ring = sim_ring_election(args)
    winner = "bully" if bully["total_messages"] <= ring["total_messages"] else "chang_roberts_ring"
    return {
        "leader_agree": bully["leader"] == ring["leader"],
        "elected_leader": bully["leader"],
        "lower_message_algo": winner,
        "comparison": {
            "bully": {"total_messages": bully["total_messages"], "rounds": bully["rounds"]},
            "chang_roberts_ring": {"total_messages": ring["total_messages"], "rounds": ring["rounds"]},
        },
    }


def sim_crash_recovery(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate a leader crash triggering re-election, then optional node rejoin."""
    raw_ids = args.get("node_ids")
    if not isinstance(raw_ids, list) or len(raw_ids) < 2:
        raise ValueError("node_ids must contain at least 2 nodes")
    node_ids = [int(x) for x in raw_ids]
    failed = int(args.get("failed_leader", max(node_ids)))
    alive = [x for x in node_ids if x != failed]
    if not alive:
        raise ValueError("no alive nodes left after crash")
    detector = int(args.get("detector", min(alive)))
    algo = str(args.get("algorithm", "bully")).lower()
    runner = sim_bully_election if algo == "bully" else sim_ring_election

    failover = runner({"node_ids": node_ids, "initiator": detector, "crashed": [failed]})
    rejoin_node = args.get("rejoin_node")
    rejoin_res: dict[str, Any] | None = None
    if rejoin_node is not None:
        rn = int(rejoin_node)
        if rn not in node_ids:
            node_ids = sorted(node_ids + [rn])
        rejoin_res = runner({"node_ids": node_ids, "initiator": rn, "crashed": []})

    return {
        "algorithm": algo,
        "failed_leader": failed,
        "failover_leader": failover["leader"],
        "failover_messages": failover["total_messages"],
        "rejoin_leader": rejoin_res["leader"] if rejoin_res else None,
        "rejoin_preempted": bool(rejoin_res and rejoin_res["leader"] != failover["leader"]),
        "rejoin_messages": rejoin_res["total_messages"] if rejoin_res else 0,
    }


def audit_election_config(args: dict[str, Any]) -> dict[str, Any]:
    """Audit leader-election configuration for scalability and flapping risks."""
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100
    algo = str(cfg.get("algorithm", "bully")).lower()
    n = int(cfg.get("node_count", 5))

    if algo == "bully" and n > 20:
        findings.append({"severity": "high", "issue": "bully_quadratic_storm", "detail": "Bully O(N^2) messages explode above 20 nodes"})
        score -= 28
    if n < 3:
        findings.append({"severity": "medium", "issue": "minimal_cluster", "detail": "fewer than 3 nodes provides limited failover redundancy"})
        score -= 15
    if not cfg.get("heartbeat_timeout_ms"):
        findings.append({"severity": "high", "issue": "missing_heartbeat_timeout", "detail": "no failure-detection timeout configured"})
        score -= 25
    if cfg.get("auto_reclaim_on_rejoin", True) and algo == "bully":
        findings.append({"severity": "low", "issue": "flapping_preemption_risk", "detail": "higher-ID rejoin triggers unnecessary leadership swap"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "sim_bully_election": sim_bully_election,
    "sim_ring_election": sim_ring_election,
    "compare_election_algos": compare_election_algos,
    "sim_crash_recovery": sim_crash_recovery,
    "audit_election_config": audit_election_config,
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
