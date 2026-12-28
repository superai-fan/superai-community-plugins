"""Pure-Python interval algebra, sweep-line concurrency, and gap discovery toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-interval-tree-ops"

Interval = tuple[float, float]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_intervals",
        "description": "Merge overlapping or adjacent intervals and summarize coverage.",
        "input_schema": {
            "type": "object",
            "properties": {
                "intervals": {"type": "array", "description": "List of [start, end] pairs."},
                "merge_adjacent": {"type": "boolean", "default": True},
            },
            "required": ["intervals"],
        },
    },
    {
        "name": "intersect_intervals",
        "description": "Compute intersection between two interval sets A and B.",
        "input_schema": {
            "type": "object",
            "properties": {
                "set_a": {"type": "array"},
                "set_b": {"type": "array"},
            },
            "required": ["set_a", "set_b"],
        },
    },
    {
        "name": "subtract_intervals",
        "description": "Compute set difference A \\ B (or complement of B over [domain_start, domain_end]).",
        "input_schema": {
            "type": "object",
            "properties": {
                "set_a": {"type": "array"},
                "set_b": {"type": "array"},
                "domain": {"type": "array", "description": "Optional [start, end] used if set_a omitted."},
            },
            "required": ["set_b"],
        },
    },
    {
        "name": "peak_concurrency",
        "description": "Run sweep-line concurrency analysis returning peak overlap and windows.",
        "input_schema": {
            "type": "object",
            "properties": {
                "intervals": {"type": "array"},
            },
            "required": ["intervals"],
        },
    },
    {
        "name": "find_gaps",
        "description": "Find uncovered free gaps within [window_start, window_end].",
        "input_schema": {
            "type": "object",
            "properties": {
                "intervals": {"type": "array"},
                "window_start": {"type": "number"},
                "window_end": {"type": "number"},
                "min_gap": {"type": "number", "default": 0.0},
            },
            "required": ["intervals", "window_start", "window_end"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_num(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be numeric")
    fv = float(val)
    if not math.isfinite(fv):
        raise ValueError(f"{label} must be finite")
    return fv


def _parse_interval(raw: Any, label: str) -> Interval:
    if isinstance(raw, dict) and "start" in raw and "end" in raw:
        s_raw, e_raw = raw["start"], raw["end"]
    elif isinstance(raw, (list, tuple)) and len(raw) == 2:
        s_raw, e_raw = raw[0], raw[1]
    else:
        raise ValueError(f"{label} must be [start, end] or {{'start': s, 'end': e}}")
    start = _parse_num(s_raw, f"{label}.start")
    end = _parse_num(e_raw, f"{label}.end")
    if end < start:
        raise ValueError(f"{label} has end ({end}) < start ({start})")
    return (start, end)


def _parse_intervals(raw: Any, label: str) -> list[Interval]:
    if not isinstance(raw, list):
        raise ValueError(f"{label} must be a list of intervals")
    return [_parse_interval(item, f"{label}[{idx}]") for idx, item in enumerate(raw)]


def _fmt_num(x: float) -> int | float:
    if math.isfinite(x) and abs(x - round(x)) < 1e-12:
        return int(round(x))
    return round(x, 9)


def _fmt_interval(iv: Interval) -> list[int | float]:
    return [_fmt_num(iv[0]), _fmt_num(iv[1])]


def _merge(intervals: Sequence[Interval], merge_adjacent: bool = True, eps: float = 1e-12) -> list[Interval]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda iv: (iv[0], iv[1]))
    merged: list[Interval] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_s, prev_e = merged[-1]
        overlaps = start <= prev_e + eps if merge_adjacent else start < prev_e - eps
        if overlaps:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return merged


def _intersect(a_raw: Sequence[Interval], b_raw: Sequence[Interval], eps: float = 1e-12) -> list[Interval]:
    a = _merge(a_raw, merge_adjacent=False, eps=eps)
    b = _merge(b_raw, merge_adjacent=False, eps=eps)
    out: list[Interval] = []
    i = j = 0
    while i < len(a) and j < len(b):
        lo = max(a[i][0], b[j][0])
        hi = min(a[i][1], b[j][1])
        if hi > lo + eps:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def _subtract(a_raw: Sequence[Interval], b_raw: Sequence[Interval], eps: float = 1e-12) -> list[Interval]:
    a = _merge(a_raw, merge_adjacent=True, eps=eps)
    b = _merge(b_raw, merge_adjacent=True, eps=eps)
    if not a or not b:
        return a
    out: list[Interval] = []
    j = 0
    for a_s, a_e in a:
        cur = a_s
        while j < len(b) and b[j][1] <= cur + eps:
            j += 1
        k = j
        while k < len(b) and b[k][0] < a_e - eps:
            b_s, b_e = b[k]
            if b_s > cur + eps:
                out.append((cur, b_s))
            cur = max(cur, b_e)
            if cur >= a_e - eps:
                break
            k += 1
        if cur < a_e - eps:
            out.append((cur, a_e))
    return out


def _total_length(intervals: Sequence[Interval]) -> float:
    return sum(max(0.0, e - s) for s, e in intervals)


def _tool_merge(args: dict[str, Any]) -> dict[str, Any]:
    raw = _parse_intervals(args.get("intervals"), "intervals")
    merge_adj = bool(args.get("merge_adjacent", True))
    merged = _merge(raw, merge_adjacent=merge_adj)
    covered = _total_length(merged)
    span = (merged[-1][1] - merged[0][0]) if merged else 0.0
    return {
        "input_count": len(raw),
        "merged_count": len(merged),
        "merged": [_fmt_interval(iv) for iv in merged],
        "total_coverage": round(covered, 9),
        "span": round(span, 9),
        "density": round(covered / span, 6) if span > 0 else 0.0,
    }


def _tool_intersect(args: dict[str, Any]) -> dict[str, Any]:
    set_a = _parse_intervals(args.get("set_a"), "set_a")
    set_b = _parse_intervals(args.get("set_b"), "set_b")
    inter = _intersect(set_a, set_b)
    return {
        "intersection_count": len(inter),
        "intersection": [_fmt_interval(iv) for iv in inter],
        "total_overlap": round(_total_length(inter), 9),
    }


def _tool_subtract(args: dict[str, Any]) -> dict[str, Any]:
    set_b = _parse_intervals(args.get("set_b"), "set_b")
    if "set_a" in args and args.get("set_a") is not None:
        set_a = _parse_intervals(args.get("set_a"), "set_a")
    elif "domain" in args and args.get("domain") is not None:
        set_a = [_parse_interval(args.get("domain"), "domain")]
    else:
        raise ValueError("provide either set_a or domain")
    diff = _subtract(set_a, set_b)
    return {
        "difference_count": len(diff),
        "difference": [_fmt_interval(iv) for iv in diff],
        "remaining_length": round(_total_length(diff), 9),
    }


def _tool_peak_concurrency(args: dict[str, Any]) -> dict[str, Any]:
    raw = _parse_intervals(args.get("intervals"), "intervals")
    events: list[tuple[float, int]] = []
    for s, e in raw:
        if e > s:
            events.append((s, 1))
            events.append((e, -1))
    if not events:
        return {
            "interval_count": len(raw),
            "peak": 0,
            "peak_windows": [],
            "total_peak_duration": 0.0,
            "total_area": 0.0,
            "segments": [],
        }

    # Process end events (-1) before start events (+1) at equal timestamps (half-open semantics)
    events.sort(key=lambda ev: (ev[0], ev[1]))
    cur = 0
    peak = 0
    segments: list[dict[str, Any]] = []
    idx = 0
    n = len(events)
    while idx < n:
        t = events[idx][0]
        while idx < n and events[idx][0] == t:
            cur += events[idx][1]
            idx += 1
        if cur > peak:
            peak = cur
        if idx < n and cur > 0:
            nxt_t = events[idx][0]
            if nxt_t > t:
                segments.append({"interval": [_fmt_num(t), _fmt_num(nxt_t)], "concurrency": cur})

    peak_windows = [seg["interval"] for seg in segments if seg["concurrency"] == peak]
    peak_dur = sum(w[1] - w[0] for w in peak_windows)
    area = sum((seg["interval"][1] - seg["interval"][0]) * seg["concurrency"] for seg in segments)
    return {
        "interval_count": len(raw),
        "peak": peak,
        "peak_windows": peak_windows,
        "total_peak_duration": round(peak_dur, 9),
        "total_area": round(area, 9),
        "segments": segments,
    }


def _tool_find_gaps(args: dict[str, Any]) -> dict[str, Any]:
    raw = _parse_intervals(args.get("intervals"), "intervals")
    w_start = _parse_num(args.get("window_start"), "window_start")
    w_end = _parse_num(args.get("window_end"), "window_end")
    min_gap = _parse_num(args.get("min_gap", 0.0), "min_gap")
    if w_end < w_start:
        raise ValueError("window_end must be >= window_start")
    if min_gap < 0:
        raise ValueError("min_gap must be >= 0")

    clipped = _subtract([(w_start, w_end)], raw)
    gaps = [iv for iv in clipped if (iv[1] - iv[0]) >= min_gap - 1e-12]
    longest = max((iv[1] - iv[0] for iv in gaps), default=0.0)
    total_gap = _total_length(gaps)
    window_len = w_end - w_start
    busy = max(0.0, window_len - _total_length(clipped))
    return {
        "window": [_fmt_num(w_start), _fmt_num(w_end)],
        "min_gap": _fmt_num(min_gap),
        "gap_count": len(gaps),
        "gaps": [_fmt_interval(iv) for iv in gaps],
        "longest_gap": round(longest, 9),
        "total_gap_length": round(total_gap, 9),
        "busy_ratio": round(busy / window_len, 6) if window_len > 0 else 0.0,
    }


_DISPATCH = {
    "merge_intervals": _tool_merge,
    "intersect_intervals": _tool_intersect,
    "subtract_intervals": _tool_subtract,
    "peak_concurrency": _tool_peak_concurrency,
    "find_gaps": _tool_find_gaps,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="interval_tree_ops")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
