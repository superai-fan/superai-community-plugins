"""Offline sliding-window, fixed-window, and token-bucket WAF rate-limit simulator."""

from __future__ import annotations

import argparse
from collections import deque
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-waf-ratelimit-sim"

TOOL_SPEC = [
    {
        "name": "simulate_sliding_window",
        "description": "Replay request events through an exact per-client sliding-window limiter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number"},
                "max_requests": {"type": "integer"},
                "ban_sec": {"type": "number"},
                "key_by_route": {"type": "boolean"},
            },
            "required": ["events", "window_sec", "max_requests"],
        },
    },
    {
        "name": "simulate_token_bucket",
        "description": "Replay request events through a per-client token-bucket rate limiter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "refill_rate": {"type": "number"},
                "capacity": {"type": "number"},
                "key_by_route": {"type": "boolean"},
            },
            "required": ["events", "refill_rate", "capacity"],
        },
    },
    {
        "name": "simulate_fixed_window",
        "description": "Replay request events through a fixed-window counter limiter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number"},
                "max_requests": {"type": "integer"},
                "key_by_route": {"type": "boolean"},
            },
            "required": ["events", "window_sec", "max_requests"],
        },
    },
    {
        "name": "compare_algorithms",
        "description": "Compare sliding-window, fixed-window, and token-bucket limits on the same trace.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number"},
                "max_requests": {"type": "integer"},
            },
            "required": ["events", "window_sec", "max_requests"],
        },
    },
    {
        "name": "tune_window_threshold",
        "description": "Sweep sliding-window max_requests thresholds to optimize bot recall vs human FPR.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "window_sec": {"type": "number"},
                "candidates": {"type": "array", "items": {"type": "integer"}},
                "max_fpr": {"type": "number"},
            },
            "required": ["events", "window_sec"],
        },
    },
]


def _normalize_events(events: Any) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list of objects.")
    norm: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"Event at index {idx} must be an object.")
        ts = float(ev.get("ts", 0.0))
        client = str(ev.get("client") or "unknown").strip()
        route = str(ev.get("route") or "/").strip()
        label = str(ev.get("label") or "human").strip().lower()
        norm.append({"ts": ts, "client": client, "route": route, "is_bot": label in ("bot", "abuse", "attack", "malicious")})
    norm.sort(key=lambda e: e["ts"])
    return norm


def _event_key(ev: dict[str, Any], key_by_route: bool) -> str:
    return f"{ev['client']}|{ev['route']}" if key_by_route else ev["client"]


def _compute_metrics(decisions: list[tuple[dict[str, Any], bool]]) -> dict[str, Any]:
    tp = fp = tn = fn = 0
    blocked_clients: set[str] = set()
    for ev, blocked in decisions:
        if blocked:
            blocked_clients.add(ev["client"])
        if ev["is_bot"] and blocked:
            tp += 1
        elif (not ev["is_bot"]) and blocked:
            fp += 1
        elif (not ev["is_bot"]) and (not blocked):
            tn += 1
        else:
            fn += 1
    total = len(decisions)
    bots = tp + fn
    humans = fp + tn
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / bots if bots else 0.0
    fpr = fp / humans if humans else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "total_requests": total,
        "allowed_count": tn + fn,
        "blocked_count": tp + fp,
        "block_rate": round((tp + fp) / total, 4) if total else 0.0,
        "tp_bots_blocked": tp,
        "fp_humans_blocked": fp,
        "tn_humans_allowed": tn,
        "fn_bots_missed": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_positive_rate": round(fpr, 4),
        "f1": round(f1, 4),
        "unique_blocked_clients": len(blocked_clients),
    }


def simulate_sliding_window(args: dict[str, Any]) -> dict[str, Any]:
    events = _normalize_events(args.get("events"))
    window_sec = float(args.get("window_sec", 0.0))
    max_req = int(args.get("max_requests", 0))
    ban_sec = max(0.0, float(args.get("ban_sec", 0.0)))
    key_by_route = bool(args.get("key_by_route", False))
    if window_sec <= 0 or max_req < 1:
        raise ValueError("'window_sec' must be > 0 and 'max_requests' must be >= 1.")

    windows: dict[str, deque[float]] = {}
    banned_until: dict[str, float] = {}
    decisions: list[tuple[dict[str, Any], bool]] = []

    for ev in events:
        key = _event_key(ev, key_by_route)
        ts = ev["ts"]
        if key in banned_until and ts < banned_until[key]:
            decisions.append((ev, True))
            continue
        dq = windows.setdefault(key, deque())
        cutoff = ts - window_sec
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= max_req:
            if ban_sec > 0:
                banned_until[key] = ts + ban_sec
            decisions.append((ev, True))
        else:
            dq.append(ts)
            decisions.append((ev, False))

    return {
        "algorithm": "sliding_window",
        "window_sec": window_sec,
        "max_requests": max_req,
        "ban_sec": ban_sec,
        "metrics": _compute_metrics(decisions),
    }


def simulate_token_bucket(args: dict[str, Any]) -> dict[str, Any]:
    events = _normalize_events(args.get("events"))
    refill_rate = float(args.get("refill_rate", 0.0))
    capacity = float(args.get("capacity", 0.0))
    key_by_route = bool(args.get("key_by_route", False))
    if refill_rate <= 0 or capacity < 1.0:
        raise ValueError("'refill_rate' must be > 0 and 'capacity' must be >= 1.")

    buckets: dict[str, tuple[float, float]] = {}
    decisions: list[tuple[dict[str, Any], bool]] = []
    for ev in events:
        key = _event_key(ev, key_by_route)
        ts = ev["ts"]
        if key not in buckets:
            tokens, last_ts = capacity, ts
        else:
            tokens, last_ts = buckets[key]
            elapsed = max(0.0, ts - last_ts)
            tokens = min(capacity, tokens + elapsed * refill_rate)
            last_ts = ts
        if tokens >= 1.0:
            tokens -= 1.0
            decisions.append((ev, False))
        else:
            decisions.append((ev, True))
        buckets[key] = (tokens, last_ts)

    return {
        "algorithm": "token_bucket",
        "refill_rate": refill_rate,
        "capacity": capacity,
        "metrics": _compute_metrics(decisions),
    }


def simulate_fixed_window(args: dict[str, Any]) -> dict[str, Any]:
    events = _normalize_events(args.get("events"))
    window_sec = float(args.get("window_sec", 0.0))
    max_req = int(args.get("max_requests", 0))
    key_by_route = bool(args.get("key_by_route", False))
    if window_sec <= 0 or max_req < 1:
        raise ValueError("'window_sec' must be > 0 and 'max_requests' must be >= 1.")

    counts: dict[tuple[str, int], int] = {}
    decisions: list[tuple[dict[str, Any], bool]] = []
    for ev in events:
        key = _event_key(ev, key_by_route)
        bucket = int(math.floor(ev["ts"] / window_sec))
        curr = counts.get((key, bucket), 0)
        if curr >= max_req:
            decisions.append((ev, True))
        else:
            counts[(key, bucket)] = curr + 1
            decisions.append((ev, False))

    return {
        "algorithm": "fixed_window",
        "window_sec": window_sec,
        "max_requests": max_req,
        "metrics": _compute_metrics(decisions),
    }


def compare_algorithms(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    window_sec = float(args.get("window_sec", 0.0))
    max_req = int(args.get("max_requests", 0))
    if window_sec <= 0 or max_req < 1:
        raise ValueError("'window_sec' must be > 0 and 'max_requests' must be >= 1.")

    sw = simulate_sliding_window({"events": events, "window_sec": window_sec, "max_requests": max_req})
    fw = simulate_fixed_window({"events": events, "window_sec": window_sec, "max_requests": max_req})
    tb = simulate_token_bucket({
        "events": events,
        "refill_rate": max_req / window_sec,
        "capacity": float(max_req),
    })
    results = [sw, fw, tb]
    results.sort(key=lambda r: (r["metrics"]["f1"], -r["metrics"]["false_positive_rate"]), reverse=True)
    return {
        "recommended": results[0]["algorithm"],
        "comparison": results,
    }


def tune_window_threshold(args: dict[str, Any]) -> dict[str, Any]:
    events = args.get("events")
    window_sec = float(args.get("window_sec", 0.0))
    if window_sec <= 0:
        raise ValueError("'window_sec' must be > 0.")
    raw_cands = args.get("candidates")
    candidates = [int(c) for c in raw_cands if int(c) >= 1] if isinstance(raw_cands, list) and raw_cands else [1, 2, 3, 5, 8, 12, 20]
    max_fpr = float(args.get("max_fpr", 0.05))

    rows: list[dict[str, Any]] = []
    for cap in sorted(set(candidates)):
        res = simulate_sliding_window({"events": events, "window_sec": window_sec, "max_requests": cap})
        m = res["metrics"]
        rows.append({"max_requests": cap, "meets_fpr_cap": m["false_positive_rate"] <= max_fpr, **m})

    feasible = [r for r in rows if r["meets_fpr_cap"]]
    pool = feasible if feasible else rows
    best = max(pool, key=lambda r: (r["f1"], r["recall"], -r["false_positive_rate"], -r["max_requests"]))
    return {
        "window_sec": window_sec,
        "max_fpr": max_fpr,
        "recommended_max_requests": best["max_requests"],
        "best_metrics": best,
        "sweep": rows,
    }


_HANDLERS = {
    "simulate_sliding_window": simulate_sliding_window,
    "simulate_token_bucket": simulate_token_bucket,
    "simulate_fixed_window": simulate_fixed_window,
    "compare_algorithms": compare_algorithms,
    "tune_window_threshold": tune_window_threshold,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WAF rate-limit and bot-burst simulator CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
