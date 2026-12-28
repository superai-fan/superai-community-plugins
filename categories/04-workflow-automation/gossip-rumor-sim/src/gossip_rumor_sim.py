"""Pure-stdlib epidemic and SWIM gossip convergence simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-gossip-rumor-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sim_gossip_spread",
        "description": "Simulate push, pull, or push_pull rumor dissemination across N nodes.",
        "input_schema": {
            "type": "object",
            "required": ["node_count"],
            "properties": {
                "node_count": {"type": "integer"},
                "fanout": {"type": "integer"},
                "mode": {"type": "string"},
                "max_rounds": {"type": "integer"},
                "seed": {"type": "integer"},
                "initial_infected": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_gossip_modes",
        "description": "Compare push, pull, and push_pull rounds and message overhead.",
        "input_schema": {
            "type": "object",
            "required": ["node_count"],
            "properties": {
                "node_count": {"type": "integer"},
                "fanout": {"type": "integer"},
                "max_rounds": {"type": "integer"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "sim_partition_merge",
        "description": "Simulate rumor convergence after two partitioned subgroups reconnect.",
        "input_schema": {
            "type": "object",
            "required": ["group_alpha_size", "group_beta_size"],
            "properties": {
                "group_alpha_size": {"type": "integer"},
                "group_beta_size": {"type": "integer"},
                "fanout": {"type": "integer"},
                "mode": {"type": "string"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "estimate_swim_overhead",
        "description": "Estimate SWIM indirect probe overhead and false-suspicion probability.",
        "input_schema": {
            "type": "object",
            "required": ["node_count", "protocol_period_sec"],
            "properties": {
                "node_count": {"type": "integer"},
                "protocol_period_sec": {"type": "number"},
                "indirect_k": {"type": "integer"},
                "packet_drop_prob": {"type": "number"},
                "message_bytes": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_gossip_config",
        "description": "Audit gossip cluster fanout, interval, and suspicion parameters.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "config": {"type": "object"},
            },
        },
    },
]

_MODES = ("push", "pull", "push_pull")


def _run_spread(
    node_count: int,
    fanout: int,
    mode: str,
    max_rounds: int,
    seed: int,
    initial_infected: int,
) -> dict[str, Any]:
    if node_count < 2:
        raise ValueError("node_count must be >= 2")
    if fanout < 1:
        raise ValueError("fanout must be >= 1")
    if mode not in _MODES:
        raise ValueError(f"mode must be one of {_MODES}")
    if max_rounds < 1:
        raise ValueError("max_rounds must be >= 1")

    rng = random.Random(seed)
    init_k = max(1, min(node_count, initial_infected))
    infected = [False] * node_count
    for i in range(init_k):
        infected[i] = True

    history: list[dict[str, Any]] = []
    total_messages = 0
    redundant_messages = 0
    converged_round: int | None = 0 if init_k == node_count else None

    for r in range(1, max_rounds + 1):
        new_infected = list(infected)
        round_msgs = 0
        round_redundant = 0

        for u in range(node_count):
            if mode == "push" and not infected[u]:
                continue
            if mode == "pull" and infected[u]:
                continue
            # Sample up to fanout distinct peers.
            peers = [p for p in range(node_count) if p != u]
            chosen = rng.sample(peers, min(fanout, len(peers)))
            for v in chosen:
                if mode == "push":
                    round_msgs += 1
                    if infected[v]:
                        round_redundant += 1
                    else:
                        new_infected[v] = True
                elif mode == "pull":
                    round_msgs += 1
                    if infected[v]:
                        new_infected[u] = True
                    else:
                        round_redundant += 1
                else:  # push_pull
                    round_msgs += 2
                    if infected[u] and not infected[v]:
                        new_infected[v] = True
                    elif infected[v] and not infected[u]:
                        new_infected[u] = True
                    else:
                        round_redundant += 2

        infected = new_infected
        total_messages += round_msgs
        redundant_messages += round_redundant
        count = sum(infected)
        history.append({"round": r, "infected": count, "coverage": round(count / node_count, 4), "messages": round_msgs})
        if count == node_count:
            converged_round = r
            break

    final_count = sum(infected)
    return {
        "mode": mode,
        "node_count": node_count,
        "fanout": fanout,
        "converged": final_count == node_count,
        "converged_round": converged_round,
        "final_infected": final_count,
        "final_coverage": round(final_count / node_count, 4),
        "total_messages": total_messages,
        "redundant_ratio": round(redundant_messages / total_messages, 4) if total_messages else 0.0,
        "history": history,
    }


def sim_gossip_spread(args: dict[str, Any]) -> dict[str, Any]:
    """Run seeded deterministic epidemic gossip spread."""
    return _run_spread(
        int(args.get("node_count", 0)),
        int(args.get("fanout", 3)),
        str(args.get("mode", "push_pull")).lower(),
        int(args.get("max_rounds", 30)),
        int(args.get("seed", 42)),
        int(args.get("initial_infected", 1)),
    )


def compare_gossip_modes(args: dict[str, Any]) -> dict[str, Any]:
    """Compare push, pull, and push_pull dissemination performance."""
    n = int(args.get("node_count", 0))
    fanout = int(args.get("fanout", 3))
    max_rounds = int(args.get("max_rounds", 30))
    seed = int(args.get("seed", 42))
    results = []
    for mode in _MODES:
        res = _run_spread(n, fanout, mode, max_rounds, seed, 1)
        results.append({k: v for k, v in res.items() if k != "history"})
    results.sort(key=lambda r: (not r["converged"], r["converged_round"] or max_rounds + 1, r["total_messages"]))
    return {"fastest_mode": results[0]["mode"], "comparison": results}


def sim_partition_merge(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate healing when group_alpha already knows rumor and group_beta does not."""
    a_size = int(args.get("group_alpha_size", 0))
    b_size = int(args.get("group_beta_size", 0))
    if a_size < 1 or b_size < 1:
        raise ValueError("group_alpha_size and group_beta_size must be >= 1")
    return _run_spread(
        a_size + b_size,
        int(args.get("fanout", 3)),
        str(args.get("mode", "push_pull")).lower(),
        int(args.get("max_rounds", 30)),
        int(args.get("seed", 42)),
        a_size,
    )


def estimate_swim_overhead(args: dict[str, Any]) -> dict[str, Any]:
    """Estimate SWIM protocol bandwidth and false-suspicion rate under packet loss."""
    n = int(args.get("node_count", 0))
    period = float(args.get("protocol_period_sec", 0.0))
    if n < 2 or period <= 0.0:
        raise ValueError("require node_count >= 2 and protocol_period_sec > 0")
    indirect_k = max(0, int(args.get("indirect_k", 3)))
    drop_p = float(args.get("packet_drop_prob", 0.02))
    if not 0.0 <= drop_p <= 1.0:
        raise ValueError("packet_drop_prob must be in [0, 1]")
    msg_bytes = max(1, int(args.get("message_bytes", 128)))

    # Direct ping+ack = 2 msgs; if direct fails, 2*indirect_k indirect msgs.
    direct_fail_p = 1.0 - (1.0 - drop_p) ** 2
    expected_msgs_per_node = 2.0 + direct_fail_p * (2.0 * indirect_k)
    cluster_msgs_per_sec = (n * expected_msgs_per_node) / period
    # False suspicion occurs if direct probe and all k indirect probes fail.
    indirect_path_ok = (1.0 - drop_p) ** 4
    false_suspicion_p = direct_fail_p * ((1.0 - indirect_path_ok) ** indirect_k)
    return {
        "node_count": n,
        "expected_msgs_per_node_per_period": round(expected_msgs_per_node, 3),
        "cluster_msgs_per_sec": round(cluster_msgs_per_sec, 2),
        "cluster_kib_per_sec": round((cluster_msgs_per_sec * msg_bytes) / 1024.0, 3),
        "false_suspicion_prob": round(false_suspicion_p, 6),
        "expected_rounds_to_spread": round(math.log2(n) + 1.0, 2),
    }


def audit_gossip_config(args: dict[str, Any]) -> dict[str, Any]:
    """Audit gossip parameters for slow convergence or flapping risks."""
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100
    fanout = int(cfg.get("fanout", 3))
    n = int(cfg.get("node_count", 10))
    period = float(cfg.get("protocol_period_sec", 1.0))

    if fanout < 2 and n > 4:
        findings.append({"severity": "high", "issue": "low_fanout", "detail": "fanout < 2 slows convergence and risks missed updates"})
        score -= 25
    if fanout > max(10, int(math.ceil(math.log2(max(2, n))) * 3)):
        findings.append({"severity": "medium", "issue": "excessive_fanout", "detail": "high fanout wastes cluster bandwidth"})
        score -= 15
    if period > 5.0:
        findings.append({"severity": "medium", "issue": "slow_gossip_period", "detail": "protocol_period_sec > 5s delays failure detection"})
        score -= 14
    if not cfg.get("suspicion_multiplier"):
        findings.append({"severity": "low", "issue": "no_suspicion_grace", "detail": "missing suspicion window increases false node evictions"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "sim_gossip_spread": sim_gossip_spread,
    "compare_gossip_modes": compare_gossip_modes,
    "sim_partition_merge": sim_partition_merge,
    "estimate_swim_overhead": estimate_swim_overhead,
    "audit_gossip_config": audit_gossip_config,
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
