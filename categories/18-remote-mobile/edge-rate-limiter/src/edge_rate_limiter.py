"""Multi-region edge rate-limit synchronization and overshoot simulator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-edge-rate-limiter"

_STRATEGIES = ("central", "gossip", "local_burst", "hybrid")

_DEFAULT_POPS: list[dict[str, Any]] = [
    {"id": "pop-a", "load_per_tick": 6, "rtt_ms": 25},
    {"id": "pop-b", "load_per_tick": 5, "rtt_ms": 75},
    {"id": "pop-c", "load_per_tick": 4, "rtt_ms": 130},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_multi_pop_limiter",
        "description": "Simulate deterministic multi-PoP rate limiting under a sync strategy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit_per_window": {"type": "integer", "description": "Global allowed calls per window."},
                "pops": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of PoPs with id, load_per_tick, rtt_ms, optional spike_ticks.",
                },
                "strategy": {"type": "string", "enum": list(_STRATEGIES)},
                "window_ms": {"type": "integer"},
                "tick_ms": {"type": "integer"},
                "total_windows": {"type": "integer"},
                "sync_interval_ms": {"type": "integer"},
                "local_burst_ratio": {"type": "number"},
            },
            "required": ["limit_per_window"],
        },
    },
    {
        "name": "compare_sync_strategies",
        "description": "Compare central, gossip, local_burst, and hybrid strategies against SLOs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit_per_window": {"type": "integer"},
                "pops": {"type": "array", "items": {"type": "object"}},
                "window_ms": {"type": "integer"},
                "tick_ms": {"type": "integer"},
                "total_windows": {"type": "integer"},
                "sync_interval_ms": {"type": "integer"},
                "local_burst_ratio": {"type": "number"},
                "max_overshoot_pct": {"type": "number"},
                "max_avg_latency_ms": {"type": "number"},
            },
            "required": ["limit_per_window"],
        },
    },
    {
        "name": "compute_overshoot_bounds",
        "description": "Compute analytical worst-case quota overshoot bounds for multi-PoP sync.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pop_count": {"type": "integer"},
                "limit_per_window": {"type": "integer"},
                "window_ms": {"type": "integer"},
                "sync_interval_ms": {"type": "integer"},
                "max_skew_ms": {"type": "number"},
                "clock_drift_ms": {"type": "number"},
                "local_burst_ratio": {"type": "number"},
            },
            "required": ["pop_count", "limit_per_window", "window_ms", "sync_interval_ms"],
        },
    },
    {
        "name": "plan_quota_allocation",
        "description": "Allocate global quota across PoPs with equal, weighted, or headroom-reserved pools.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "global_limit": {"type": "integer"},
                "pops": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["equal", "weighted", "headroom_reserved"]},
                "reserve_ratio": {"type": "number"},
                "burst_multiplier": {"type": "number"},
            },
            "required": ["global_limit", "pops"],
        },
    },
]


def _positive_int(val: Any, name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return val


def _non_neg_num(val: Any, name: str, default: float = 0.0) -> float:
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a number")
    out = float(val)
    if not math.isfinite(out) or out < 0:
        raise ValueError(f"{name} must be >= 0")
    return out


def _normalize_pops(raw: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    source = _DEFAULT_POPS if not raw else raw
    if not isinstance(source, list) or len(source) == 0:
        raise ValueError("pops must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(source):
        if not isinstance(item, dict):
            raise ValueError(f"pops[{idx}] must be an object")
        pop_id = str(item.get("id") or f"pop-{idx + 1}").strip()
        if not pop_id or pop_id in seen:
            raise ValueError(f"Duplicate or empty pop id: {pop_id}")
        seen.add(pop_id)
        load = _non_neg_num(item.get("load_per_tick", 1), f"pops[{idx}].load_per_tick", 1.0)
        rtt = _non_neg_num(item.get("rtt_ms", 40.0), f"pops[{idx}].rtt_ms", 40.0)
        spike_mult = _non_neg_num(item.get("spike_multiplier", 1.0), f"pops[{idx}].spike_multiplier", 1.0)
        spike_ticks_raw = item.get("spike_ticks", [])
        spike_ticks = {int(t) for t in spike_ticks_raw} if isinstance(spike_ticks_raw, list) else set()
        normalized.append({
            "id": pop_id,
            "load_per_tick": int(round(load)),
            "rtt_ms": rtt,
            "spike_multiplier": max(1.0, spike_mult),
            "spike_ticks": spike_ticks,
        })
    return normalized


def simulate_multi_pop_limiter(
    limit_per_window: int,
    pops: list[dict[str, Any]] | None = None,
    strategy: str = "gossip",
    window_ms: int = 1000,
    tick_ms: int = 100,
    total_windows: int = 3,
    sync_interval_ms: int = 200,
    local_burst_ratio: float = 0.25,
) -> dict[str, Any]:
    """Run a deterministic tick-based simulation across edge PoPs."""
    limit = _positive_int(limit_per_window, "limit_per_window")
    win_ms = _positive_int(window_ms, "window_ms")
    step_ms = _positive_int(tick_ms, "tick_ms")
    windows = _positive_int(total_windows, "total_windows")
    sync_ms = _positive_int(sync_interval_ms, "sync_interval_ms")
    if strategy not in _STRATEGIES:
        raise ValueError(f"strategy must be one of {_STRATEGIES}")
    if step_ms > win_ms:
        raise ValueError("tick_ms cannot exceed window_ms")
    burst_ratio = _non_neg_num(local_burst_ratio, "local_burst_ratio", 0.25)
    if burst_ratio > 1.0:
        raise ValueError("local_burst_ratio must be <= 1.0")

    pop_list = _normalize_pops(pops)
    ticks_per_window = max(1, win_ms // step_ms)
    sync_every_ticks = max(1, sync_ms // step_ms)
    pop_count = len(pop_list)
    fair_share = max(1, limit // pop_count)

    total_offered = 0
    total_allowed = 0
    total_rejected = 0
    total_overshoot = 0
    max_window_allowed = 0
    latency_weight_sum = 0.0
    per_pop = {p["id"]: {"offered": 0, "allowed": 0, "rejected": 0} for p in pop_list}
    window_summaries: list[dict[str, Any]] = []

    for w_idx in range(windows):
        global_used = 0
        observed = [0 for _ in pop_list]
        local_used = [0 for _ in pop_list]
        pending_deltas = [0 for _ in pop_list]
        w_offered = 0
        w_allowed = 0
        w_rejected = 0

        for t_idx in range(ticks_per_window):
            global_tick = w_idx * ticks_per_window + t_idx
            tick_grants = [0 for _ in pop_list]
            for i, pop in enumerate(pop_list):
                incoming = pop["load_per_tick"]
                if global_tick in pop["spike_ticks"]:
                    incoming = int(round(incoming * pop["spike_multiplier"]))
                w_offered += incoming
                per_pop[pop["id"]]["offered"] += incoming

                if strategy == "central":
                    remaining = max(0, limit - global_used)
                    granted = min(incoming, remaining)
                    global_used += granted
                    latency_weight_sum += incoming * pop["rtt_ms"]
                elif strategy == "gossip":
                    est_used = observed[i] + local_used[i]
                    remaining = max(0, limit - est_used)
                    granted = min(incoming, remaining)
                    local_used[i] += granted
                    pending_deltas[i] += granted
                    latency_weight_sum += incoming * 2.0
                elif strategy == "local_burst":
                    cap = int(math.ceil(fair_share * (1.0 + burst_ratio)))
                    remaining = max(0, cap - local_used[i])
                    granted = min(incoming, remaining)
                    local_used[i] += granted
                    pending_deltas[i] += granted
                    latency_weight_sum += incoming * 1.5
                else:
                    local_cap = max(1, int(math.floor(fair_share * (1.0 - burst_ratio))))
                    if local_used[i] < local_cap:
                        fast = min(incoming, local_cap - local_used[i])
                        overflow_in = incoming - fast
                        local_used[i] += fast
                        global_used += fast
                        latency_weight_sum += fast * 2.0
                    else:
                        fast = 0
                        overflow_in = incoming
                    if overflow_in > 0:
                        est_remaining = max(0, limit - global_used)
                        slow = min(overflow_in, est_remaining)
                        global_used += slow
                        local_used[i] += slow
                        latency_weight_sum += overflow_in * pop["rtt_ms"]
                    else:
                        slow = 0
                    granted = fast + slow

                tick_grants[i] = granted
                w_allowed += granted
                w_rejected += incoming - granted
                per_pop[pop["id"]]["allowed"] += granted
                per_pop[pop["id"]]["rejected"] += incoming - granted

            if strategy in {"gossip", "local_burst"} and (t_idx + 1) % sync_every_ticks == 0:
                total_pending = sum(pending_deltas)
                for i in range(pop_count):
                    observed[i] += total_pending - pending_deltas[i]
                    pending_deltas[i] = 0

        overshoot = max(0, w_allowed - limit)
        total_offered += w_offered
        total_allowed += w_allowed
        total_rejected += w_rejected
        total_overshoot += overshoot
        max_window_allowed = max(max_window_allowed, w_allowed)
        window_summaries.append({
            "window": w_idx + 1,
            "offered": w_offered,
            "allowed": w_allowed,
            "rejected": w_rejected,
            "overshoot": overshoot,
        })

    total_cap = limit * windows
    overshoot_pct = round((total_overshoot / total_cap) * 100.0, 2) if total_cap > 0 else 0.0
    avg_latency = round(latency_weight_sum / total_offered, 2) if total_offered > 0 else 0.0
    reject_pct = round((total_rejected / total_offered) * 100.0, 2) if total_offered > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "limit_per_window": limit,
        "window_ms": win_ms,
        "sync_interval_ms": sync_ms,
        "total_windows": windows,
        "total_offered": total_offered,
        "total_allowed": total_allowed,
        "total_rejected": total_rejected,
        "reject_rate_pct": reject_pct,
        "total_overshoot": total_overshoot,
        "overshoot_pct": overshoot_pct,
        "max_window_allowed": max_window_allowed,
        "avg_added_latency_ms": avg_latency,
        "per_pop": per_pop,
        "windows": window_summaries,
    }


def compare_sync_strategies(
    limit_per_window: int,
    pops: list[dict[str, Any]] | None = None,
    window_ms: int = 1000,
    tick_ms: int = 100,
    total_windows: int = 3,
    sync_interval_ms: int = 200,
    local_burst_ratio: float = 0.25,
    max_overshoot_pct: float = 5.0,
    max_avg_latency_ms: float = 35.0,
) -> dict[str, Any]:
    """Compare all sync strategies against overshoot and added-latency SLO thresholds."""
    max_over = _non_neg_num(max_overshoot_pct, "max_overshoot_pct", 5.0)
    max_lat = _non_neg_num(max_avg_latency_ms, "max_avg_latency_ms", 35.0)

    comparisons: list[dict[str, Any]] = []
    for strat in _STRATEGIES:
        sim = simulate_multi_pop_limiter(
            limit_per_window=limit_per_window,
            pops=pops,
            strategy=strat,
            window_ms=window_ms,
            tick_ms=tick_ms,
            total_windows=total_windows,
            sync_interval_ms=sync_interval_ms,
            local_burst_ratio=local_burst_ratio,
        )
        meets_over = sim["overshoot_pct"] <= max_over
        meets_lat = sim["avg_added_latency_ms"] <= max_lat
        score = round(sim["overshoot_pct"] * 2.0 + sim["avg_added_latency_ms"] * 0.5, 2)
        comparisons.append({
            "strategy": strat,
            "overshoot_pct": sim["overshoot_pct"],
            "avg_added_latency_ms": sim["avg_added_latency_ms"],
            "total_allowed": sim["total_allowed"],
            "total_rejected": sim["total_rejected"],
            "meets_overshoot_slo": meets_over,
            "meets_latency_slo": meets_lat,
            "meets_all_slos": meets_over and meets_lat,
            "penalty_score": score,
        })

    comparisons.sort(key=lambda r: (not r["meets_all_slos"], r["penalty_score"]))
    best = comparisons[0]
    return {
        "plugin_id": PLUGIN_ID,
        "slo": {"max_overshoot_pct": max_over, "max_avg_latency_ms": max_lat},
        "recommended_strategy": best["strategy"],
        "any_meets_all_slos": any(c["meets_all_slos"] for c in comparisons),
        "rankings": comparisons,
    }


def compute_overshoot_bounds(
    pop_count: int,
    limit_per_window: int,
    window_ms: int,
    sync_interval_ms: int,
    max_skew_ms: float = 0.0,
    clock_drift_ms: float = 0.0,
    local_burst_ratio: float = 0.2,
) -> dict[str, Any]:
    """Compute analytical upper bounds for eventual-consistency quota overshoot."""
    n_pops = _positive_int(pop_count, "pop_count")
    limit = _positive_int(limit_per_window, "limit_per_window")
    win_ms = _positive_int(window_ms, "window_ms")
    sync_ms = _positive_int(sync_interval_ms, "sync_interval_ms")
    skew = _non_neg_num(max_skew_ms, "max_skew_ms", 0.0)
    drift = _non_neg_num(clock_drift_ms, "clock_drift_ms", 0.0)
    burst = _non_neg_num(local_burst_ratio, "local_burst_ratio", 0.2)
    if burst > 2.0:
        raise ValueError("local_burst_ratio must be <= 2.0")

    effective_blind_ms = min(float(win_ms), sync_ms + skew + drift)
    blind_fraction = effective_blind_ms / float(win_ms)
    gossip_worst_extra = int(math.ceil(limit * blind_fraction * max(0, n_pops - 1)))
    burst_worst_extra = int(math.ceil(limit * burst))
    hybrid_worst_extra = int(math.ceil(limit * min(blind_fraction, burst * 0.5)))

    recommended_sync_ms = max(25, int(math.floor(win_ms / max(2, n_pops * 2))))
    risk_level = (
        "critical" if gossip_worst_extra > limit else
        ("elevated" if gossip_worst_extra > limit * 0.25 else "controlled")
    )

    return {
        "plugin_id": PLUGIN_ID,
        "pop_count": n_pops,
        "limit_per_window": limit,
        "effective_blind_window_ms": round(effective_blind_ms, 2),
        "blind_window_fraction": round(blind_fraction, 4),
        "bounds": {
            "central_extra_calls": 0,
            "gossip_max_extra_calls": gossip_worst_extra,
            "gossip_max_overshoot_pct": round((gossip_worst_extra / limit) * 100.0, 2),
            "local_burst_max_extra_calls": burst_worst_extra,
            "local_burst_max_overshoot_pct": round((burst_worst_extra / limit) * 100.0, 2),
            "hybrid_estimated_extra_calls": hybrid_worst_extra,
        },
        "risk_level": risk_level,
        "recommended_max_sync_interval_ms": recommended_sync_ms,
    }


def plan_quota_allocation(
    global_limit: int,
    pops: list[dict[str, Any]],
    mode: str = "weighted",
    reserve_ratio: float = 0.2,
    burst_multiplier: float = 1.25,
) -> dict[str, Any]:
    """Distribute global quota across edge PoPs and optionally hold a shared reserve pool."""
    total = _positive_int(global_limit, "global_limit")
    if mode not in {"equal", "weighted", "headroom_reserved"}:
        raise ValueError("mode must be equal, weighted, or headroom_reserved")
    if not isinstance(pops, list) or len(pops) == 0:
        raise ValueError("pops must be a non-empty list")
    reserve = _non_neg_num(reserve_ratio, "reserve_ratio", 0.2)
    if reserve >= 1.0:
        raise ValueError("reserve_ratio must be < 1.0")
    burst_mult = _non_neg_num(burst_multiplier, "burst_multiplier", 1.25)
    if burst_mult < 1.0:
        raise ValueError("burst_multiplier must be >= 1.0")

    weights: list[float] = []
    pop_ids: list[str] = []
    for idx, item in enumerate(pops):
        if not isinstance(item, dict):
            raise ValueError(f"pops[{idx}] must be an object")
        pid = str(item.get("id") or f"pop-{idx + 1}").strip()
        if pid in pop_ids:
            raise ValueError(f"Duplicate pop id: {pid}")
        pop_ids.append(pid)
        w = _non_neg_num(item.get("weight", 1.0), f"pops[{idx}].weight", 1.0)
        weights.append(max(0.01, w))

    reserve_pool = int(round(total * reserve)) if mode == "headroom_reserved" else 0
    distributable = total - reserve_pool
    if mode == "equal":
        shares = [1.0 / len(pop_ids)] * len(pop_ids)
    else:
        wsum = sum(weights)
        shares = [w / wsum for w in weights]

    raw_allocs = [int(math.floor(distributable * s)) for s in shares]
    remainder = distributable - sum(raw_allocs)
    for i in range(remainder):
        raw_allocs[i % len(raw_allocs)] += 1

    allocations: list[dict[str, Any]] = []
    starvation_flags: list[str] = []
    for pid, share, base_quota in zip(pop_ids, shares, raw_allocs):
        burst_cap = int(math.ceil(base_quota * burst_mult))
        starvation_risk = base_quota < 1
        if starvation_risk:
            starvation_flags.append(pid)
        allocations.append({
            "id": pid,
            "share_pct": round(share * 100.0, 2),
            "base_quota": base_quota,
            "burst_cap": burst_cap,
            "starvation_risk": starvation_risk,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "mode": mode,
        "global_limit": total,
        "distributed_quota": distributable,
        "shared_reserve_pool": reserve_pool,
        "allocations": allocations,
        "starvation_risk_pops": starvation_flags,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for edge-rate-limiter."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_multi_pop_limiter":
        return simulate_multi_pop_limiter(**args)
    if name == "compare_sync_strategies":
        return compare_sync_strategies(**args)
    if name == "compute_overshoot_bounds":
        return compute_overshoot_bounds(**args)
    if name == "plan_quota_allocation":
        return plan_quota_allocation(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Multi-region edge rate-limit simulator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
