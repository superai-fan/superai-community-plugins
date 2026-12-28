"""Pure-stdlib single-decree Paxos and Flexible-Quorum consensus simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-paxos-quorum-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_paxos_round",
        "description": "Simulate single-decree Paxos Prepare/Promise/Accept/Accepted phases.",
        "input_schema": {
            "type": "object",
            "required": ["acceptors", "ballot", "proposed_value"],
            "properties": {
                "acceptors": {"type": "array"},
                "ballot": {"type": "integer"},
                "proposed_value": {"type": "string"},
                "phase1_quorum": {"type": "integer"},
                "phase2_quorum": {"type": "integer"},
                "reachable": {"type": "array"},
            },
        },
    },
    {
        "name": "simulate_dueling_proposers",
        "description": "Replay alternating proposer ballot rounds to illustrate livelock and backoff.",
        "input_schema": {
            "type": "object",
            "required": ["node_count", "rounds"],
            "properties": {
                "node_count": {"type": "integer"},
                "rounds": {"type": "integer"},
                "resolve_on_round": {"type": "integer"},
            },
        },
    },
    {
        "name": "check_flexible_quorum",
        "description": "Validate Flexible Quorum safety invariants (R + W > N and W + W > N).",
        "input_schema": {
            "type": "object",
            "required": ["node_count", "read_quorum", "write_quorum"],
            "properties": {
                "node_count": {"type": "integer"},
                "read_quorum": {"type": "integer"},
                "write_quorum": {"type": "integer"},
            },
        },
    },
    {
        "name": "calc_quorum_availability",
        "description": "Compute exact binomial availability for read/write quorums.",
        "input_schema": {
            "type": "object",
            "required": ["node_count", "read_quorum", "write_quorum", "node_up_prob"],
            "properties": {
                "node_count": {"type": "integer"},
                "read_quorum": {"type": "integer"},
                "write_quorum": {"type": "integer"},
                "node_up_prob": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_quorum_policy",
        "description": "Audit Paxos and flexible-quorum settings for safety and liveness defects.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]


def _at_least_k_prob(n: int, k: int, p: float) -> float:
    total = 0.0
    for up in range(k, n + 1):
        total += math.comb(n, up) * (p ** up) * ((1.0 - p) ** (n - up))
    return total


def simulate_paxos_round(args: dict[str, Any]) -> dict[str, Any]:
    """Run one single-decree Paxos round across acceptor dicts."""
    raw_acc = args.get("acceptors")
    if not isinstance(raw_acc, list) or not raw_acc:
        raise ValueError("acceptors must be a non-empty list")
    ballot = int(args.get("ballot", 1))
    proposed = args.get("proposed_value")
    n = len(raw_acc)
    maj = (n // 2) + 1
    q1 = int(args.get("phase1_quorum", maj))
    q2 = int(args.get("phase2_quorum", maj))
    if not (1 <= q1 <= n and 1 <= q2 <= n):
        raise ValueError("phase1_quorum and phase2_quorum must be within [1, N]")

    acceptors: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_acc):
        if isinstance(raw, str):
            acceptors.append({"id": raw, "promised_ballot": 0, "accepted_ballot": 0, "accepted_value": None})
        elif isinstance(raw, dict):
            acceptors.append(
                {
                    "id": str(raw.get("id", f"a{idx}")),
                    "promised_ballot": int(raw.get("promised_ballot", 0)),
                    "accepted_ballot": int(raw.get("accepted_ballot", 0)),
                    "accepted_value": raw.get("accepted_value"),
                }
            )
        else:
            raise ValueError(f"acceptors[{idx}] must be string or object")

    reachable = set(str(x) for x in args.get("reachable")) if args.get("reachable") is not None else {a["id"] for a in acceptors}
    promises: list[dict[str, Any]] = []
    phase1_nacks: list[str] = []

    for acc in acceptors:
        if acc["id"] not in reachable:
            phase1_nacks.append(acc["id"])
            continue
        if ballot > acc["promised_ballot"]:
            acc["promised_ballot"] = ballot
            promises.append({"id": acc["id"], "accepted_ballot": acc["accepted_ballot"], "accepted_value": acc["accepted_value"]})
        else:
            phase1_nacks.append(acc["id"])

    if len(promises) < q1:
        return {
            "phase_reached": "prepare_failed",
            "committed": False,
            "ballot": ballot,
            "chosen_value": None,
            "promises": len(promises),
            "phase1_quorum": q1,
            "phase1_nacks": phase1_nacks,
        }

    # Adopt the value with the highest previously accepted ballot, if any.
    prior = [p for p in promises if p["accepted_value"] is not None]
    if prior:
        highest = max(prior, key=lambda p: p["accepted_ballot"])
        chosen = highest["accepted_value"]
        adopted_existing = True
    else:
        chosen = proposed
        adopted_existing = False

    accepted_by: list[str] = []
    phase2_nacks: list[str] = []
    for acc in acceptors:
        if acc["id"] not in reachable:
            phase2_nacks.append(acc["id"])
            continue
        if ballot >= acc["promised_ballot"]:
            acc["accepted_ballot"] = ballot
            acc["accepted_value"] = chosen
            accepted_by.append(acc["id"])
        else:
            phase2_nacks.append(acc["id"])

    committed = len(accepted_by) >= q2
    return {
        "phase_reached": "committed" if committed else "accept_failed",
        "committed": committed,
        "ballot": ballot,
        "proposed_value": proposed,
        "chosen_value": chosen if committed else None,
        "adopted_existing_value": adopted_existing,
        "promises": len(promises),
        "accepted_count": len(accepted_by),
        "accepted_by": accepted_by,
        "phase2_nacks": phase2_nacks,
        "acceptors_after": acceptors,
    }


def simulate_dueling_proposers(args: dict[str, Any]) -> dict[str, Any]:
    """Replay two proposers preempting each other until backoff breaks the cycle."""
    n = int(args.get("node_count", 3))
    rounds = int(args.get("rounds", 6))
    resolve_at = args.get("resolve_on_round")
    if n < 1 or rounds < 1:
        raise ValueError("node_count and rounds must be >= 1")

    trace: list[dict[str, Any]] = []
    promised = 0
    decided = False
    decided_round: int | None = None
    decided_value: str | None = None

    for r in range(1, rounds + 1):
        proposer = "p1" if r % 2 == 1 else "p2"
        value = "alpha" if proposer == "p1" else "beta"
        ballot = promised + 1
        promised = ballot
        if resolve_at is not None and r >= int(resolve_at):
            decided = True
            decided_round = r
            decided_value = value
            trace.append({"round": r, "proposer": proposer, "ballot": ballot, "outcome": "committed", "value": value})
            break
        trace.append({"round": r, "proposer": proposer, "ballot": ballot, "outcome": "preempted_by_peer", "value": value})

    return {
        "node_count": n,
        "rounds_executed": len(trace),
        "livelocked": not decided,
        "decided": decided,
        "decided_round": decided_round,
        "decided_value": decided_value,
        "trace": trace,
    }


def check_flexible_quorum(args: dict[str, Any]) -> dict[str, Any]:
    """Verify R + W > N (read-write intersection) and W + W > N (write-write)."""
    n = int(args.get("node_count", 0))
    r = int(args.get("read_quorum", 0))
    w = int(args.get("write_quorum", 0))
    if n < 1 or not (1 <= r <= n) or not (1 <= w <= n):
        raise ValueError("require N >= 1 and 1 <= R, W <= N")

    rw_ok = (r + w) > n
    ww_ok = (w + w) > n
    return {
        "node_count": n,
        "read_quorum": r,
        "write_quorum": w,
        "rw_sum": r + w,
        "ww_sum": w + w,
        "read_write_safe": rw_ok,
        "write_write_safe": ww_ok,
        "strict_safe": rw_ok and ww_ok,
        "max_read_failures": n - r,
        "max_write_failures": n - w,
        "is_majority_paxos": r == (n // 2) + 1 and w == (n // 2) + 1,
    }


def calc_quorum_availability(args: dict[str, Any]) -> dict[str, Any]:
    """Compute exact binomial read and write availability under node up probability."""
    n = int(args.get("node_count", 0))
    r = int(args.get("read_quorum", 0))
    w = int(args.get("write_quorum", 0))
    p = float(args.get("node_up_prob", 0.0))
    if n < 1 or not (1 <= r <= n) or not (1 <= w <= n):
        raise ValueError("require N >= 1 and 1 <= R, W <= N")
    if not 0.0 <= p <= 1.0:
        raise ValueError("node_up_prob must be in [0, 1]")

    r_avail = _at_least_k_prob(n, r, p)
    w_avail = _at_least_k_prob(n, w, p)
    return {
        "node_count": n,
        "read_quorum": r,
        "write_quorum": w,
        "node_up_prob": p,
        "read_availability": round(r_avail, 6),
        "write_availability": round(w_avail, 6),
        "read_nines": round(-math.log10(max(1e-12, 1.0 - r_avail)), 2) if r_avail < 1.0 else 12.0,
        "write_nines": round(-math.log10(max(1e-12, 1.0 - w_avail)), 2) if w_avail < 1.0 else 12.0,
        "safe_intersection": (r + w) > n,
    }


def audit_quorum_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit Paxos/flexible-quorum policy parameters for safety and liveness."""
    pol = args.get("policy")
    if not isinstance(pol, dict):
        raise ValueError("policy must be an object")
    n = int(pol.get("node_count", 3))
    r = int(pol.get("read_quorum", (n // 2) + 1))
    w = int(pol.get("write_quorum", (n // 2) + 1))
    findings: list[dict[str, str]] = []
    score = 100

    if r + w <= n:
        findings.append({"severity": "high", "issue": "stale_read_risk", "detail": "R + W <= N violates quorum intersection"})
        score -= 40
    if w + w <= n:
        findings.append({"severity": "high", "issue": "split_write_risk", "detail": "2*W <= N allows conflicting committed writes"})
        score -= 35
    if not pol.get("randomized_backoff", False):
        findings.append({"severity": "medium", "issue": "dueling_proposer_risk", "detail": "missing randomized proposer backoff risks livelock"})
        score -= 15
    if w == n and n > 1:
        findings.append({"severity": "medium", "issue": "zero_write_tolerance", "detail": "W == N blocks all writes if a single node fails"})
        score -= 15

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "simulate_paxos_round": simulate_paxos_round,
    "simulate_dueling_proposers": simulate_dueling_proposers,
    "check_flexible_quorum": check_flexible_quorum,
    "calc_quorum_availability": calc_quorum_availability,
    "audit_quorum_policy": audit_quorum_policy,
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
