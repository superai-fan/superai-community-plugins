"""Pure-stdlib state-based CRDT simulator (G/PN-Counter, G/OR-Set, LWW-Register)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-crdt-pn-counter"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sim_pn_counter",
        "description": "Replay G-Counter or PN-Counter replica operations and merge to convergence.",
        "input_schema": {
            "type": "object",
            "required": ["replicas", "ops"],
            "properties": {
                "replicas": {"type": "array"},
                "ops": {"type": "array"},
                "mode": {"type": "string"},
            },
        },
    },
    {
        "name": "sim_or_set",
        "description": "Replay G-Set or OR-Set add/remove ops with add-wins tag semantics.",
        "input_schema": {
            "type": "object",
            "required": ["replicas", "ops"],
            "properties": {
                "replicas": {"type": "array"},
                "ops": {"type": "array"},
                "mode": {"type": "string"},
            },
        },
    },
    {
        "name": "sim_lww_register",
        "description": "Merge concurrent LWW-Register writes using (timestamp, replica_id) order.",
        "input_schema": {
            "type": "object",
            "required": ["writes"],
            "properties": {
                "writes": {"type": "array"},
            },
        },
    },
    {
        "name": "verify_merge_laws",
        "description": "Verify commutativity, idempotence, and associativity for CRDT states.",
        "input_schema": {
            "type": "object",
            "required": ["crdt_type", "states"],
            "properties": {
                "crdt_type": {"type": "string"},
                "states": {"type": "array"},
            },
        },
    },
    {
        "name": "simulate_partition_sync",
        "description": "Simulate two partitioned PN-Counter groups diverging then syncing.",
        "input_schema": {
            "type": "object",
            "required": ["group_alpha", "group_beta", "ops"],
            "properties": {
                "group_alpha": {"type": "array"},
                "group_beta": {"type": "array"},
                "ops": {"type": "array"},
            },
        },
    },
]


def _merge_dict_max(left: dict[str, int], right: dict[str, int]) -> dict[str, int]:
    keys = set(left.keys()) | set(right.keys())
    return {k: max(int(left.get(k, 0)), int(right.get(k, 0))) for k in sorted(keys)}


def _merge_pn(left: dict[str, dict[str, int]], right: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    return {"pos": _merge_dict_max(left["pos"], right["pos"]), "neg": _merge_dict_max(left["neg"], right["neg"])}


def _pn_value(state: dict[str, dict[str, int]]) -> int:
    return sum(state["pos"].values()) - sum(state["neg"].values())


def _merge_gset(left: list[str], right: list[str]) -> list[str]:
    return sorted(set(left) | set(right))


def _merge_orset(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    adds = sorted(set(tuple(x) for x in left["adds"]) | set(tuple(x) for x in right["adds"]))
    removes = sorted(set(left["removes"]) | set(right["removes"]))
    return {"adds": [list(x) for x in adds], "removes": removes}


def _merge_lww(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    l_key = (float(left["ts"]), str(left["replica"]))
    r_key = (float(right["ts"]), str(right["replica"]))
    return dict(left) if l_key >= r_key else dict(right)


def sim_pn_counter(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate G-Counter or PN-Counter updates across replicas and merge."""
    replicas_raw = args.get("replicas")
    ops = args.get("ops")
    mode = str(args.get("mode", "pn_counter")).lower()
    if mode not in {"g_counter", "pn_counter"}:
        raise ValueError("mode must be g_counter or pn_counter")
    if not isinstance(replicas_raw, list) or not replicas_raw:
        raise ValueError("replicas must be a non-empty list")
    if not isinstance(ops, list):
        raise ValueError("ops must be a list")

    replicas = {str(r) for r in replicas_raw}
    states: dict[str, dict[str, dict[str, int]]] = {
        r: {"pos": {x: 0 for x in replicas}, "neg": {x: 0 for x in replicas}}
        for r in sorted(replicas)
    }

    for idx, op in enumerate(ops):
        if not isinstance(op, dict):
            raise ValueError(f"ops[{idx}] must be an object")
        r = str(op.get("replica", ""))
        if r not in states:
            raise ValueError(f"unknown replica '{r}'")
        delta = int(op.get("delta", 0))
        if mode == "g_counter" and delta < 0:
            raise ValueError("g_counter does not allow negative deltas")
        if delta >= 0:
            states[r]["pos"][r] += delta
        else:
            states[r]["neg"][r] += abs(delta)

    pre_merge = {r: _pn_value(st) for r, st in sorted(states.items())}
    merged = {"pos": {x: 0 for x in replicas}, "neg": {x: 0 for x in replicas}}
    for r in sorted(states):
        merged = _merge_pn(merged, states[r])

    return {
        "mode": mode,
        "pre_merge_values": pre_merge,
        "converged_value": _pn_value(merged),
        "merged_state": merged,
    }


def sim_or_set(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate G-Set or add-wins OR-Set operations across replicas."""
    replicas_raw = args.get("replicas")
    ops = args.get("ops")
    mode = str(args.get("mode", "or_set")).lower()
    if mode not in {"g_set", "or_set"}:
        raise ValueError("mode must be g_set or or_set")
    if not isinstance(replicas_raw, list) or not replicas_raw:
        raise ValueError("replicas must be a non-empty list")
    if not isinstance(ops, list):
        raise ValueError("ops must be a list")

    states: dict[str, dict[str, Any]] = {str(r): {"adds": [], "removes": []} for r in replicas_raw}
    tag_seq = 0
    for idx, op in enumerate(ops):
        r = str(op.get("replica", ""))
        if r not in states:
            raise ValueError(f"unknown replica '{r}'")
        action = str(op.get("op", "add")).lower()
        item = str(op.get("item", ""))
        if not item:
            raise ValueError(f"ops[{idx}] missing item")
        if action == "add":
            tag_seq += 1
            tag = str(op.get("tag", f"{r}-{tag_seq}"))
            states[r]["adds"].append([item, tag])
        elif action == "remove":
            if mode == "g_set":
                raise ValueError("g_set does not support remove")
            obs = op.get("observed_tags")
            if obs is None:
                obs = [t for val, t in states[r]["adds"] if val == item]
            states[r]["removes"].extend(str(t) for t in obs)
        else:
            raise ValueError(f"unsupported op '{action}'")

    merged: dict[str, Any] = {"adds": [], "removes": []}
    for r in sorted(states):
        merged = _merge_orset(merged, states[r])

    removed_set = set(merged["removes"])
    surviving = sorted({item for item, tag in merged["adds"] if tag not in removed_set})
    return {
        "mode": mode,
        "total_add_dots": len(merged["adds"]),
        "total_tombstones": len(removed_set),
        "converged_elements": surviving,
        "element_count": len(surviving),
    }


def sim_lww_register(args: dict[str, Any]) -> dict[str, Any]:
    """Merge concurrent LWW-Register writes using (ts, replica) tie-breaking."""
    writes = args.get("writes")
    if not isinstance(writes, list) or not writes:
        raise ValueError("writes must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    for idx, w in enumerate(writes):
        if not isinstance(w, dict) or "ts" not in w or "replica" not in w:
            raise ValueError(f"writes[{idx}] requires 'ts' and 'replica'")
        normalized.append({"value": w.get("value"), "ts": float(w["ts"]), "replica": str(w["replica"])})

    winner = normalized[0]
    for candidate in normalized[1:]:
        winner = _merge_lww(winner, candidate)

    # Verify reverse replay gives identical winner.
    rev_winner = normalized[-1]
    for candidate in reversed(normalized[:-1]):
        rev_winner = _merge_lww(rev_winner, candidate)

    return {
        "write_count": len(normalized),
        "winner": winner,
        "order_independent": winner == rev_winner,
        "conflicts_resolved": max(0, len(normalized) - 1),
    }


def verify_merge_laws(args: dict[str, Any]) -> dict[str, Any]:
    """Verify commutativity, idempotence, and associativity across sample states."""
    crdt_type = str(args.get("crdt_type", "")).lower()
    states = args.get("states")
    if not isinstance(states, list) or len(states) < 2:
        raise ValueError("states must contain at least 2 sample states")

    if crdt_type == "pn_counter":
        merge_fn = _merge_pn
    elif crdt_type == "g_set":
        merge_fn = _merge_gset
    elif crdt_type == "or_set":
        merge_fn = _merge_orset
    elif crdt_type == "lww_register":
        merge_fn = _merge_lww
    else:
        raise ValueError(f"unsupported crdt_type: {crdt_type}")

    idempotent = all(merge_fn(st, st) == st for st in states)
    commutative = True
    for i in range(len(states)):
        for j in range(i + 1, len(states)):
            if merge_fn(states[i], states[j]) != merge_fn(states[j], states[i]):
                commutative = False
                break
    associative = True
    if len(states) >= 3:
        first, second, third = states[0], states[1], states[2]
        if merge_fn(merge_fn(first, second), third) != merge_fn(first, merge_fn(second, third)):
            associative = False

    return {
        "crdt_type": crdt_type,
        "sample_count": len(states),
        "idempotent": idempotent,
        "commutative": commutative,
        "associative": associative,
        "all_laws_hold": idempotent and commutative and associative,
    }


def simulate_partition_sync(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate two partitioned PN-Counter replica groups diverging then syncing."""
    g_alpha = [str(r) for r in (args.get("group_alpha") or [])]
    g_beta = [str(r) for r in (args.get("group_beta") or [])]
    ops = args.get("ops") or []
    if not g_alpha or not g_beta:
        raise ValueError("group_alpha and group_beta must be non-empty lists")

    all_reps = sorted(set(g_alpha) | set(g_beta))
    state_alpha = {"pos": {r: 0 for r in all_reps}, "neg": {r: 0 for r in all_reps}}
    state_beta = {"pos": {r: 0 for r in all_reps}, "neg": {r: 0 for r in all_reps}}
    set_alpha = set(g_alpha)

    for op in ops:
        r = str(op.get("replica", ""))
        delta = int(op.get("delta", 0))
        target = state_alpha if r in set_alpha else state_beta
        if r not in all_reps:
            raise ValueError(f"unknown replica '{r}'")
        if delta >= 0:
            target["pos"][r] += delta
        else:
            target["neg"][r] += abs(delta)

    val_alpha = _pn_value(state_alpha)
    val_beta = _pn_value(state_beta)
    healed = _merge_pn(state_alpha, state_beta)
    healed_val = _pn_value(healed)
    return {
        "diverged": val_alpha != val_beta,
        "value_alpha_before": val_alpha,
        "value_beta_before": val_beta,
        "converged_value_after": healed_val,
        "converged": True,
    }


_DISPATCH = {
    "sim_pn_counter": sim_pn_counter,
    "sim_or_set": sim_or_set,
    "sim_lww_register": sim_lww_register,
    "verify_merge_laws": verify_merge_laws,
    "simulate_partition_sync": simulate_partition_sync,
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
