"""Pure-stdlib temporal AS-OF (backward/forward/nearest) event-stream join engine."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-stream-join-asof"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "asof_join",
        "description": "Join left and right event streams using backward, forward, or nearest AS-OF semantics.",
        "input_schema": {
            "type": "object",
            "required": ["left", "right"],
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "ts_field": {"type": "string"},
                "key_field": {"type": "string"},
                "direction": {"type": "string"},
                "tolerance": {"type": "number"},
                "allow_exact_matches": {"type": "boolean"},
                "right_prefix": {"type": "string"},
            },
        },
    },
    {
        "name": "sweep_tolerance",
        "description": "Evaluate match rate and average delta across candidate tolerance windows.",
        "input_schema": {
            "type": "object",
            "required": ["left", "right", "tolerances"],
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "ts_field": {"type": "string"},
                "key_field": {"type": "string"},
                "direction": {"type": "string"},
                "tolerances": {"type": "array"},
            },
        },
    },
    {
        "name": "profile_join_lag",
        "description": "Compute matched delta quantiles and unmatched record summary.",
        "input_schema": {
            "type": "object",
            "required": ["left", "right"],
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "ts_field": {"type": "string"},
                "key_field": {"type": "string"},
                "direction": {"type": "string"},
                "tolerance": {"type": "number"},
            },
        },
    },
    {
        "name": "check_stream_order",
        "description": "Check whether event streams are monotonically sorted by timestamp per key.",
        "input_schema": {
            "type": "object",
            "required": ["left", "right"],
            "properties": {
                "left": {"type": "array"},
                "right": {"type": "array"},
                "ts_field": {"type": "string"},
                "key_field": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_asof_config",
        "description": "Audit AS-OF join configuration for lookahead bias and stale match risks.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "config": {"type": "object"},
            },
        },
    },
]

_DIRECTIONS = {"backward", "forward", "nearest"}


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _match_index(
    times: list[float],
    target: float,
    direction: str,
    allow_exact: bool,
    tolerance: float | None,
) -> int | None:
    if not times:
        return None
    cand_idx: int | None = None
    if direction == "backward":
        pos = bisect.bisect_right(times, target) - 1 if allow_exact else bisect.bisect_left(times, target) - 1
        if pos >= 0:
            cand_idx = pos
    elif direction == "forward":
        pos = bisect.bisect_left(times, target) if allow_exact else bisect.bisect_right(times, target)
        if pos < len(times):
            cand_idx = pos
    else:  # nearest
        b_pos = bisect.bisect_right(times, target) - 1 if allow_exact else bisect.bisect_left(times, target) - 1
        f_pos = bisect.bisect_left(times, target) if allow_exact else bisect.bisect_right(times, target)
        cands = [i for i in (b_pos, f_pos) if 0 <= i < len(times)]
        if cands:
            cand_idx = min(cands, key=lambda i: (abs(times[i] - target), i))

    if cand_idx is None:
        return None
    if tolerance is not None and abs(times[cand_idx] - target) > tolerance:
        return None
    return cand_idx


def asof_join(args: dict[str, Any]) -> dict[str, Any]:
    """Perform temporal AS-OF join between left and right event arrays."""
    left = args.get("left")
    right = args.get("right")
    if not isinstance(left, list) or not isinstance(right, list):
        raise ValueError("left and right must be lists")
    ts_field = str(args.get("ts_field", "ts"))
    key_field = args.get("key_field")
    direction = str(args.get("direction", "backward")).lower()
    if direction not in _DIRECTIONS:
        raise ValueError(f"direction must be one of {sorted(_DIRECTIONS)}")
    allow_exact = bool(args.get("allow_exact_matches", True))
    tol_raw = args.get("tolerance")
    tolerance = float(tol_raw) if tol_raw is not None else None
    if tolerance is not None and tolerance < 0.0:
        raise ValueError("tolerance must be >= 0")
    prefix = str(args.get("right_prefix", "right_"))

    right_groups: dict[Any, list[tuple[float, dict[str, Any]]]] = defaultdict(list)
    for idx, row in enumerate(right):
        if not isinstance(row, dict) or ts_field not in row:
            raise ValueError(f"right[{idx}] must be an object with '{ts_field}'")
        k = row.get(key_field) if key_field else "_all"
        right_groups[k].append((float(row[ts_field]), row))
    right_sorted_ts: dict[Any, list[float]] = {}
    right_sorted_rows: dict[Any, list[dict[str, Any]]] = {}
    for k, pairs in right_groups.items():
        pairs.sort(key=lambda p: p[0])
        right_sorted_ts[k] = [p[0] for p in pairs]
        right_sorted_rows[k] = [p[1] for p in pairs]

    out_rows: list[dict[str, Any]] = []
    matched = 0
    deltas: list[float] = []
    for idx, row in enumerate(left):
        if not isinstance(row, dict) or ts_field not in row:
            raise ValueError(f"left[{idx}] must be an object with '{ts_field}'")
        target_ts = float(row[ts_field])
        k = row.get(key_field) if key_field else "_all"
        times = right_sorted_ts.get(k, [])
        match_i = _match_index(times, target_ts, direction, allow_exact, tolerance)
        merged = dict(row)
        if match_i is not None:
            r_row = right_sorted_rows[k][match_i]
            matched += 1
            delta = abs(target_ts - times[match_i])
            deltas.append(delta)
            for rk, rv in r_row.items():
                if rk == key_field:
                    continue
                merged[f"{prefix}{rk}"] = rv
            merged["_asof_delta"] = round(delta, 4)
            merged["_asof_matched"] = True
        else:
            merged["_asof_delta"] = None
            merged["_asof_matched"] = False
        out_rows.append(merged)

    total = len(left)
    return {
        "direction": direction,
        "tolerance": tolerance,
        "left_count": total,
        "matched_count": matched,
        "unmatched_count": total - matched,
        "match_rate": round(matched / total, 4) if total else 1.0,
        "avg_delta": round(sum(deltas) / len(deltas), 4) if deltas else 0.0,
        "rows": out_rows,
    }


def sweep_tolerance(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate match rate and delta across tolerance values."""
    tols = args.get("tolerances")
    if not isinstance(tols, list) or not tols:
        raise ValueError("tolerances must be a non-empty list")
    curve: list[dict[str, Any]] = []
    for raw_tol in sorted({float(t) for t in tols}):
        res = asof_join(
            {
                "left": args.get("left"),
                "right": args.get("right"),
                "ts_field": args.get("ts_field", "ts"),
                "key_field": args.get("key_field"),
                "direction": args.get("direction", "backward"),
                "tolerance": raw_tol,
            }
        )
        curve.append(
            {
                "tolerance": raw_tol,
                "matched_count": res["matched_count"],
                "match_rate": res["match_rate"],
                "avg_delta": res["avg_delta"],
            }
        )
    return {"curve": curve}


def profile_join_lag(args: dict[str, Any]) -> dict[str, Any]:
    """Return p50/p95/max absolute join deltas and unmatched counts."""
    res = asof_join(args)
    deltas = [r["_asof_delta"] for r in res["rows"] if r["_asof_matched"]]
    return {
        "left_count": res["left_count"],
        "matched_count": res["matched_count"],
        "unmatched_count": res["unmatched_count"],
        "match_rate": res["match_rate"],
        "p50_delta": round(_percentile(deltas, 50.0), 4),
        "p95_delta": round(_percentile(deltas, 95.0), 4),
        "max_delta": round(max(deltas), 4) if deltas else 0.0,
    }


def _check_one_order(rows: list[dict[str, Any]], ts_field: str, key_field: str | None) -> int:
    last_ts: dict[Any, float] = {}
    inversions = 0
    for row in rows:
        k = row.get(key_field) if key_field else "_all"
        ts = float(row[ts_field])
        if k in last_ts and ts < last_ts[k]:
            inversions += 1
        last_ts[k] = ts
    return inversions


def check_stream_order(args: dict[str, Any]) -> dict[str, Any]:
    """Check whether both streams are non-decreasing in timestamp per key."""
    left = args.get("left")
    right = args.get("right")
    if not isinstance(left, list) or not isinstance(right, list):
        raise ValueError("left and right must be lists")
    ts_field = str(args.get("ts_field", "ts"))
    key_field = args.get("key_field")
    l_inv = _check_one_order(left, ts_field, key_field)
    r_inv = _check_one_order(right, ts_field, key_field)
    return {
        "left_sorted": l_inv == 0,
        "right_sorted": r_inv == 0,
        "left_inversions": l_inv,
        "right_inversions": r_inv,
    }


def audit_asof_config(args: dict[str, Any]) -> dict[str, Any]:
    """Audit AS-OF join policy for lookahead leakage and stale matches."""
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100
    direction = str(cfg.get("direction", "backward")).lower()
    is_backtest = bool(cfg.get("is_backtest", False))
    if is_backtest and direction in {"forward", "nearest"}:
        findings.append({"severity": "high", "issue": "lookahead_bias", "detail": f"direction='{direction}' leaks future records in backtest"})
        score -= 35
    if cfg.get("tolerance") is None:
        findings.append({"severity": "medium", "issue": "unbounded_staleness", "detail": "missing tolerance allows arbitrarily stale right-side rows"})
        score -= 18
    if not cfg.get("key_field"):
        findings.append({"severity": "low", "issue": "global_join_key", "detail": "no key_field specified; verify single-entity stream"})
        score -= 8
    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "asof_join": asof_join,
    "sweep_tolerance": sweep_tolerance,
    "profile_join_lag": profile_join_lag,
    "check_stream_order": check_stream_order,
    "audit_asof_config": audit_asof_config,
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
