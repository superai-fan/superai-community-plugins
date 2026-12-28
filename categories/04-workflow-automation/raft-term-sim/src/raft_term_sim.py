"""Pure-stdlib Raft-inspired distributed consensus and term-election simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-raft-term-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_quorum_safety",
        "description": "Compute majority quorum size, max tolerable failures, and split risk.",
        "input_schema": {
            "type": "object",
            "required": ["node_count"],
            "properties": {
                "node_count": {"type": "integer"},
            },
        },
    },
    {
        "name": "simulate_election",
        "description": "Simulate a Raft election round using term and log up-to-date vote rules.",
        "input_schema": {
            "type": "object",
            "required": ["nodes", "candidate"],
            "properties": {
                "nodes": {"type": "array"},
                "candidate": {"type": "string"},
                "current_term": {"type": "integer"},
                "reachable": {"type": "array"},
                "pre_vote": {"type": "boolean"},
            },
        },
    },
    {
        "name": "simulate_replication",
        "description": "Simulate leader log append and majority commit-index advancement.",
        "input_schema": {
            "type": "object",
            "required": ["node_count", "entries", "follower_acks"],
            "properties": {
                "node_count": {"type": "integer"},
                "leader_commit_index": {"type": "integer"},
                "entries": {"type": "integer"},
                "follower_acks": {"type": "object"},
            },
        },
    },
    {
        "name": "simulate_partition_heal",
        "description": "Simulate a two-way network partition, minority stall, election, and heal.",
        "input_schema": {
            "type": "object",
            "required": ["nodes", "leader", "minority"],
            "properties": {
                "nodes": {"type": "array"},
                "leader": {"type": "string"},
                "minority": {"type": "array"},
                "base_term": {"type": "integer"},
                "minority_writes": {"type": "integer"},
                "majority_writes": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_raft_config",
        "description": "Audit cluster node count, heartbeat/election timing, and pre-vote settings.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "config": {"type": "object"},
            },
        },
    },
]


def calc_quorum_safety(args: dict[str, Any]) -> dict[str, Any]:
    """Calculate majority quorum, fault tolerance, and even-cluster efficiency note."""
    nodes = int(args.get("node_count", 0))
    if nodes < 1:
        raise ValueError("node_count must be >= 1")
    quorum = (nodes // 2) + 1
    tolerable_failures = nodes - quorum
    is_even = nodes % 2 == 0
    return {
        "node_count": nodes,
        "quorum_size": quorum,
        "max_tolerable_failures": tolerable_failures,
        "is_even": is_even,
        "symmetric_split_possible": is_even,
        "recommendation": (
            f"prefer {nodes + 1} or {max(1, nodes - 1)} odd nodes to avoid equal split partitions"
            if is_even
            else "odd node count provides optimal failure tolerance per node"
        ),
    }


def _log_up_to_date(cand_term: int, cand_idx: int, voter_term: int, voter_idx: int) -> bool:
    if cand_term != voter_term:
        return cand_term > voter_term
    return cand_idx >= voter_idx


def simulate_election(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate a candidate requesting votes across reachable Raft nodes."""
    raw_nodes = args.get("nodes")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("nodes must be a non-empty list")
    cand_id = str(args.get("candidate", ""))
    current_term = int(args.get("current_term", 0))
    pre_vote = bool(args.get("pre_vote", False))

    nodes: dict[str, dict[str, Any]] = {}
    for raw in raw_nodes:
        if isinstance(raw, str):
            nodes[raw] = {"id": raw, "last_log_term": 0, "last_log_index": 0, "term": current_term}
        elif isinstance(raw, dict) and raw.get("id"):
            nid = str(raw["id"])
            nodes[nid] = {
                "id": nid,
                "last_log_term": int(raw.get("last_log_term", 0)),
                "last_log_index": int(raw.get("last_log_index", 0)),
                "term": int(raw.get("term", current_term)),
                "voted_for": raw.get("voted_for"),
            }
        else:
            raise ValueError("each node must be an id string or object with 'id'")

    if cand_id not in nodes:
        raise ValueError(f"candidate '{cand_id}' not found in nodes")

    reachable = set(str(x) for x in args.get("reachable")) if args.get("reachable") is not None else set(nodes.keys())
    quorum = (len(nodes) // 2) + 1
    next_term = current_term if pre_vote else current_term + 1
    cand = nodes[cand_id]
    votes_granted: list[str] = []
    votes_denied: list[dict[str, str]] = []

    for nid in sorted(nodes.keys()):
        voter = nodes[nid]
        if nid == cand_id:
            votes_granted.append(nid)
            continue
        if nid not in reachable:
            votes_denied.append({"node": nid, "reason": "unreachable"})
            continue
        if (not pre_vote) and voter["term"] > next_term:
            votes_denied.append({"node": nid, "reason": "higher_term"})
            continue
        if (not pre_vote) and voter.get("voted_for") not in (None, cand_id) and voter["term"] == next_term:
            votes_denied.append({"node": nid, "reason": "already_voted"})
            continue
        if not _log_up_to_date(cand["last_log_term"], cand["last_log_index"], voter["last_log_term"], voter["last_log_index"]):
            votes_denied.append({"node": nid, "reason": "stale_log"})
            continue
        votes_granted.append(nid)

    won = len(votes_granted) >= quorum
    return {
        "candidate": cand_id,
        "pre_vote": pre_vote,
        "previous_term": current_term,
        "new_term": next_term,
        "quorum_required": quorum,
        "votes_granted": votes_granted,
        "votes_denied": votes_denied,
        "vote_count": len(votes_granted),
        "elected": won,
        "role_after": "leader" if (won and not pre_vote) else ("ready_to_elect" if won else "follower"),
    }


def simulate_replication(args: dict[str, Any]) -> dict[str, Any]:
    """Compute commit-index advancement based on majority-replicated follower indices."""
    node_count = int(args.get("node_count", 0))
    if node_count < 1:
        raise ValueError("node_count must be >= 1")
    leader_commit = max(0, int(args.get("leader_commit_index", 0)))
    entries = max(0, int(args.get("entries", 0)))
    follower_acks = args.get("follower_acks") or {}
    if not isinstance(follower_acks, dict):
        raise ValueError("follower_acks must be a mapping")

    leader_last = leader_commit + entries
    quorum = (node_count // 2) + 1
    # Match indices include the leader plus each follower capped at leader_last.
    match_indices = [leader_last]
    lagging: list[dict[str, Any]] = []
    for name, raw_idx in sorted(follower_acks.items()):
        idx = max(0, min(leader_last, int(raw_idx)))
        match_indices.append(idx)
        if idx < leader_last:
            lagging.append({"node": str(name), "match_index": idx, "lag": leader_last - idx})
    while len(match_indices) < node_count:
        match_indices.append(0)
    match_indices.sort(reverse=True)
    new_commit = max(leader_commit, match_indices[quorum - 1])
    return {
        "node_count": node_count,
        "quorum_size": quorum,
        "leader_last_index": leader_last,
        "previous_commit_index": leader_commit,
        "new_commit_index": new_commit,
        "entries_committed": new_commit - leader_commit,
        "entries_pending": leader_last - new_commit,
        "lagging_followers": lagging,
    }


def simulate_partition_heal(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate a partition separating leader into a minority side, then healing."""
    raw_nodes = args.get("nodes")
    if not isinstance(raw_nodes, list) or len(raw_nodes) < 3:
        raise ValueError("nodes must contain at least 3 node IDs")
    nodes = [str(n) for n in raw_nodes]
    leader = str(args.get("leader", ""))
    minority = [str(n) for n in (args.get("minority") or [])]
    if leader not in nodes:
        raise ValueError("leader must be in nodes")
    minority_set = set(minority)
    majority = [n for n in nodes if n not in minority_set]
    quorum = (len(nodes) // 2) + 1
    base_term = int(args.get("base_term", 1))
    min_writes = max(0, int(args.get("minority_writes", 2)))
    maj_writes = max(0, int(args.get("majority_writes", 3)))

    leader_in_minority = leader in minority_set
    minority_can_commit = len(minority_set) >= quorum
    majority_can_commit = len(majority) >= quorum

    if leader_in_minority and majority_can_commit:
        new_term = base_term + 1
        new_leader = majority[0]
        stale_leader_steps_down = True
        rolled_back = min_writes
        committed_on_majority = maj_writes
    else:
        new_term = base_term
        new_leader = leader
        stale_leader_steps_down = False
        rolled_back = 0
        committed_on_majority = maj_writes + min_writes

    return {
        "quorum_size": quorum,
        "base_term": base_term,
        "post_heal_term": new_term,
        "initial_leader": leader,
        "new_leader": new_leader,
        "minority_side": sorted(minority_set),
        "majority_side": sorted(majority),
        "minority_can_commit": minority_can_commit,
        "majority_can_commit": majority_can_commit,
        "stale_leader_stepped_down": stale_leader_steps_down,
        "rolled_back_uncommitted": rolled_back,
        "committed_after_heal": committed_on_majority,
        "split_brain_prevented": not (minority_can_commit and majority_can_commit),
    }


def audit_raft_config(args: dict[str, Any]) -> dict[str, Any]:
    """Audit Raft configuration parameters for availability and election stability."""
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100
    nodes = int(cfg.get("node_count", 3))
    hb_ms = float(cfg.get("heartbeat_interval_ms", 100.0))
    elec_min = float(cfg.get("election_timeout_min_ms", 500.0))
    elec_max = float(cfg.get("election_timeout_max_ms", 1000.0))

    if nodes < 3:
        findings.append({"severity": "high", "issue": "no_fault_tolerance", "detail": "fewer than 3 nodes cannot tolerate any single failure"})
        score -= 30
    elif nodes % 2 == 0:
        findings.append({"severity": "medium", "issue": "even_node_count", "detail": "even node count adds cost without extra quorum fault tolerance"})
        score -= 14
    if elec_min < hb_ms * 5.0:
        findings.append({"severity": "high", "issue": "tight_election_timeout", "detail": "election_timeout_min_ms should be >= 5x heartbeat_interval_ms"})
        score -= 22
    if elec_max <= elec_min:
        findings.append({"severity": "high", "issue": "missing_election_jitter", "detail": "election timeout range must be randomized to avoid split votes"})
        score -= 22
    if not cfg.get("pre_vote", False):
        findings.append({"severity": "low", "issue": "pre_vote_disabled", "detail": "enable pre_vote to prevent disruptive term bumps from partitioned nodes"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "calc_quorum_safety": calc_quorum_safety,
    "simulate_election": simulate_election,
    "simulate_replication": simulate_replication,
    "simulate_partition_heal": simulate_partition_heal,
    "audit_raft_config": audit_raft_config,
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
