"""Mobile background-sync battery drain and exponential backoff simulator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-sync-backoff-lab"

_JITTER_MODES = ("none", "full", "equal", "decorrelated")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_sync_battery",
        "description": "Simulate mobile background sync wake-ups, coalescing, retries, and battery drain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "duration_hours": {"type": "number"},
                "event_interval_min": {"type": "integer"},
                "coalesce_window_min": {"type": "integer"},
                "connectivity": {"type": "string", "enum": ["good", "commute", "flaky"]},
                "max_retries": {"type": "integer"},
                "base_backoff_s": {"type": "number"},
                "cap_backoff_s": {"type": "number"},
                "jitter_mode": {"type": "string", "enum": list(_JITTER_MODES)},
                "radio_tail_s": {"type": "number"},
                "active_sync_s": {"type": "number"},
                "mah_per_radio_s": {"type": "number"},
                "battery_mah": {"type": "number"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_backoff_policies",
        "description": "Compare none, full, equal, and decorrelated jitter modes across simulated clients.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_count": {"type": "integer"},
                "attempt": {"type": "integer"},
                "base_s": {"type": "number"},
                "cap_s": {"type": "number"},
                "bucket_width_s": {"type": "number"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "compute_backoff_schedule",
        "description": "Compute deterministic per-attempt exponential backoff delays and envelopes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attempts": {"type": "integer"},
                "base_s": {"type": "number"},
                "cap_s": {"type": "number"},
                "jitter_mode": {"type": "string", "enum": list(_JITTER_MODES)},
                "seed": {"type": "integer"},
            },
            "required": ["attempts"],
        },
    },
    {
        "name": "estimate_radio_tail_budget",
        "description": "Estimate daily cellular radio-tail energy budget and savings from coalescing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "unbatched_wakes_per_day": {"type": "integer"},
                "coalesce_factor": {"type": "number"},
                "active_sync_s": {"type": "number"},
                "radio_tail_s": {"type": "number"},
                "mah_per_radio_s": {"type": "number"},
                "battery_mah": {"type": "number"},
            },
            "required": ["unbatched_wakes_per_day"],
        },
    },
]


def _next_delay(
    attempt_idx: int,
    base_s: float,
    cap_s: float,
    mode: str,
    rng: random.Random,
    prev_delay: float,
) -> float:
    raw = min(cap_s, base_s * (2.0 ** attempt_idx))
    if mode == "none":
        return raw
    if mode == "full":
        return rng.uniform(0.0, raw)
    if mode == "equal":
        return raw * 0.5 + rng.uniform(0.0, raw * 0.5)
    return min(cap_s, rng.uniform(base_s, max(base_s, prev_delay * 3.0)))


def _online_probability(connectivity: str, minute: int) -> float:
    if connectivity == "good":
        return 0.98
    if connectivity == "commute":
        cycle = minute % 60
        return 0.35 if 15 <= cycle <= 30 else 0.92
    cycle = minute % 40
    return 0.45 if cycle < 20 else 0.72


def compute_backoff_schedule(
    attempts: int,
    base_s: float = 2.0,
    cap_s: float = 120.0,
    jitter_mode: str = "full",
    seed: int = 42,
) -> dict[str, Any]:
    """Compute per-attempt backoff schedule with deterministic jitter."""
    if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1 or attempts > 30:
        raise ValueError("attempts must be an integer between 1 and 30")
    if base_s <= 0 or cap_s < base_s:
        raise ValueError("Require 0 < base_s <= cap_s")
    if jitter_mode not in _JITTER_MODES:
        raise ValueError(f"jitter_mode must be one of {_JITTER_MODES}")

    rng = random.Random(seed)
    prev = base_s
    cum_delay = 0.0
    cum_max = 0.0
    rows: list[dict[str, Any]] = []
    for idx in range(attempts):
        upper = min(cap_s, base_s * (2.0 ** idx))
        lower = upper if jitter_mode == "none" else (upper * 0.5 if jitter_mode == "equal" else 0.0)
        delay = _next_delay(idx, base_s, cap_s, jitter_mode, rng, prev)
        prev = delay
        cum_delay += delay
        cum_max += upper
        rows.append({
            "attempt": idx + 1,
            "min_s": round(lower, 2),
            "max_s": round(upper, 2),
            "sampled_delay_s": round(delay, 2),
            "cumulative_sampled_s": round(cum_delay, 2),
        })

    return {
        "plugin_id": PLUGIN_ID,
        "jitter_mode": jitter_mode,
        "seed": seed,
        "attempts": attempts,
        "total_sampled_s": round(cum_delay, 2),
        "total_max_envelope_s": round(cum_max, 2),
        "schedule": rows,
    }


def compare_backoff_policies(
    client_count: int = 200,
    attempt: int = 3,
    base_s: float = 2.0,
    cap_s: float = 60.0,
    bucket_width_s: float = 2.0,
    seed: int = 42,
) -> dict[str, Any]:
    """Measure thundering-herd peak concentration across jitter policies."""
    if client_count < 10 or attempt < 1 or base_s <= 0 or cap_s < base_s or bucket_width_s <= 0:
        raise ValueError("Invalid simulation parameters")

    results: list[dict[str, Any]] = []
    for mode in _JITTER_MODES:
        rng = random.Random(seed)
        buckets: dict[int, int] = {}
        delays: list[float] = []
        for _ in range(client_count):
            d = _next_delay(attempt - 1, base_s, cap_s, mode, rng, base_s * (2.0 ** max(0, attempt - 2)))
            delays.append(d)
            b_idx = int(d // bucket_width_s)
            buckets[b_idx] = buckets.get(b_idx, 0) + 1
        peak_count = max(buckets.values())
        peak_pct = round((peak_count / client_count) * 100.0, 2)
        avg_delay = round(sum(delays) / len(delays), 2)
        results.append({
            "jitter_mode": mode,
            "avg_delay_s": avg_delay,
            "min_delay_s": round(min(delays), 2),
            "max_delay_s": round(max(delays), 2),
            "peak_bucket_clients": peak_count,
            "peak_bucket_pct": peak_pct,
            "distinct_buckets": len(buckets),
        })

    results.sort(key=lambda r: (r["peak_bucket_pct"], r["avg_delay_s"]))
    return {
        "plugin_id": PLUGIN_ID,
        "client_count": client_count,
        "attempt": attempt,
        "recommended_mode": results[0]["jitter_mode"],
        "policies": results,
    }


def simulate_sync_battery(
    duration_hours: float = 12.0,
    event_interval_min: int = 10,
    coalesce_window_min: int = 30,
    connectivity: str = "commute",
    max_retries: int = 3,
    base_backoff_s: float = 5.0,
    cap_backoff_s: float = 180.0,
    jitter_mode: str = "full",
    radio_tail_s: float = 12.0,
    active_sync_s: float = 2.5,
    mah_per_radio_s: float = 0.045,
    battery_mah: float = 4000.0,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate background sync wake-ups, retries, radio tail time, and battery impact."""
    if duration_hours <= 0 or event_interval_min < 1 or coalesce_window_min < 1:
        raise ValueError("duration_hours, event_interval_min, and coalesce_window_min must be > 0")
    if connectivity not in {"good", "commute", "flaky"}:
        raise ValueError("connectivity must be good, commute, or flaky")
    if jitter_mode not in _JITTER_MODES:
        raise ValueError(f"jitter_mode must be one of {_JITTER_MODES}")
    if battery_mah <= 0 or mah_per_radio_s <= 0:
        raise ValueError("battery_mah and mah_per_radio_s must be > 0")

    rng = random.Random(seed)
    total_min = int(round(duration_hours * 60))
    pending_events = 0
    sync_windows = 0
    coalesced_events = 0
    wake_count = 0
    retry_count = 0
    succeeded = 0
    failed = 0
    radio_on_s = 0.0

    for minute in range(total_min):
        if minute % event_interval_min == 0:
            pending_events += 1
        if pending_events > 0 and (minute + 1) % coalesce_window_min == 0:
            sync_windows += 1
            coalesced_events += max(0, pending_events - 1)
            prev_delay = base_backoff_s
            done = False
            for attempt in range(max_retries + 1):
                wake_count += 1
                radio_on_s += active_sync_s + radio_tail_s
                if rng.random() <= _online_probability(connectivity, minute):
                    done = True
                    succeeded += 1
                    break
                if attempt < max_retries:
                    retry_count += 1
                    prev_delay = _next_delay(attempt, base_backoff_s, cap_backoff_s, jitter_mode, rng, prev_delay)
            if not done:
                failed += 1
            pending_events = 0

    mah_used = radio_on_s * mah_per_radio_s
    battery_pct = (mah_used / battery_mah) * 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "duration_hours": duration_hours,
        "connectivity": connectivity,
        "jitter_mode": jitter_mode,
        "sync_windows": sync_windows,
        "coalesced_events": coalesced_events,
        "wake_count": wake_count,
        "retry_count": retry_count,
        "succeeded_windows": succeeded,
        "failed_windows": failed,
        "radio_on_s": round(radio_on_s, 2),
        "estimated_mah": round(mah_used, 3),
        "battery_pct": round(battery_pct, 3),
    }


def estimate_radio_tail_budget(
    unbatched_wakes_per_day: int,
    coalesce_factor: float = 4.0,
    active_sync_s: float = 2.0,
    radio_tail_s: float = 12.0,
    mah_per_radio_s: float = 0.045,
    battery_mah: float = 4000.0,
) -> dict[str, Any]:
    """Compare daily cellular radio-tail energy consumption before and after batching."""
    if unbatched_wakes_per_day < 1 or coalesce_factor < 1.0 or battery_mah <= 0 or mah_per_radio_s <= 0:
        raise ValueError("Invalid energy budget parameters")

    per_wake_s = max(0.0, active_sync_s) + max(0.0, radio_tail_s)
    unbatched_mah = unbatched_wakes_per_day * per_wake_s * mah_per_radio_s
    batched_wakes = int(math.ceil(unbatched_wakes_per_day / coalesce_factor))
    batched_mah = batched_wakes * per_wake_s * mah_per_radio_s
    saved_mah = max(0.0, unbatched_mah - batched_mah)
    return {
        "plugin_id": PLUGIN_ID,
        "unbatched_wakes_per_day": unbatched_wakes_per_day,
        "batched_wakes_per_day": batched_wakes,
        "unbatched_mah": round(unbatched_mah, 3),
        "unbatched_battery_pct": round((unbatched_mah / battery_mah) * 100.0, 3),
        "batched_mah": round(batched_mah, 3),
        "batched_battery_pct": round((batched_mah / battery_mah) * 100.0, 3),
        "saved_mah": round(saved_mah, 3),
        "saved_pct_of_sync_energy": round((saved_mah / unbatched_mah) * 100.0, 2) if unbatched_mah > 0 else 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for sync-backoff-lab."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_sync_battery":
        return simulate_sync_battery(**args)
    if name == "compare_backoff_policies":
        return compare_backoff_policies(**args)
    if name == "compute_backoff_schedule":
        return compute_backoff_schedule(**args)
    if name == "estimate_radio_tail_budget":
        return estimate_radio_tail_budget(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile background-sync battery and backoff simulator.")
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
