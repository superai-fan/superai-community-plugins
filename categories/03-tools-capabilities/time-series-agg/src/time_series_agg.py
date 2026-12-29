"""Pure-stdlib time-series resampler, gap-filler, rolling SMA/EMA, and spike detector."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-time-series-agg"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resample_series",
        "description": "Bucket irregular (ts, value) points into fixed windows (mean/sum/min/max/count/p95/ohlc).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "items": {"type": "object"}},
                "window_seconds": {"type": "number"},
                "agg": {"type": "string", "enum": ["mean", "sum", "min", "max", "count", "p95", "ohlc"]},
            },
            "required": ["points", "window_seconds"],
        },
    },
    {
        "name": "fill_gaps",
        "description": "Reindex a series to regular step_seconds buckets and interpolate missing values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "items": {"type": "object"}},
                "step_seconds": {"type": "number"},
                "method": {"type": "string", "enum": ["forward", "backward", "linear", "zero"]},
            },
            "required": ["points", "step_seconds"],
        },
    },
    {
        "name": "rolling_stats",
        "description": "Compute rolling SMA, EMA, min, max, stdev, and delta over ordered points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "items": {"type": "object"}},
                "window": {"type": "integer"},
                "ema_alpha": {"type": "number"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "detect_spikes",
        "description": "Detect anomalous spikes/drops using zscore or robust MAD modified z-score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "items": {"type": "object"}},
                "method": {"type": "string", "enum": ["zscore", "mad"]},
                "threshold": {"type": "number"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "series_summary",
        "description": "Summarize trend slope, min/max timestamps, gap stats, and lag-1 autocorrelation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["points"],
        },
    },
]


def _parse_ts(val: Any) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    if isinstance(val, str):
        raw = val.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError(f"Invalid timestamp: {val!r}") from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    raise ValueError(f"Unsupported timestamp value: {val!r}")


def _iso_from_ts(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return str(ts)


def _normalize_points(points: Any) -> list[tuple[float, float]]:
    if not isinstance(points, list) or not points:
        raise ValueError("points must be a non-empty list of {ts, value} objects or [ts, value] pairs")
    parsed: list[tuple[float, float]] = []
    for entry in points:
        if isinstance(entry, dict):
            ts = _parse_ts(entry["ts"])
            raw_v = entry["value"]
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            ts = _parse_ts(entry[0])
            raw_v = entry[1]
        else:
            raise ValueError(f"Invalid point entry: {entry!r}")
        if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)) or not math.isfinite(float(raw_v)):
            raise ValueError(f"Non-numeric point value: {raw_v!r}")
        parsed.append((ts, float(raw_v)))
    parsed.sort(key=lambda p: p[0])
    return parsed


def _percentile(vals: list[float], p: float) -> float:
    svals = sorted(vals)
    if len(svals) == 1:
        return svals[0]
    pos = (p / 100.0) * (len(svals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return svals[lo]
    return svals[lo] + (pos - lo) * (svals[hi] - svals[lo])


def resample_series(points: list[Any], window_seconds: float, agg: str = "mean") -> dict[str, Any]:
    """Bucket irregular points into fixed windows."""
    if window_seconds <= 0:
        raise ValueError("window_seconds must be > 0")
    if agg not in ("mean", "sum", "min", "max", "count", "p95", "ohlc"):
        raise ValueError(f"Unsupported agg mode: {agg!r}")
    pts = _normalize_points(points)
    buckets: dict[float, list[tuple[float, float]]] = {}
    for ts, val in pts:
        bucket_start = math.floor(ts / window_seconds) * window_seconds
        buckets.setdefault(bucket_start, []).append((ts, val))

    out_buckets: list[dict[str, Any]] = []
    for bstart in sorted(buckets.keys()):
        entries = buckets[bstart]
        vals = [v for _, v in entries]
        item: dict[str, Any] = {
            "bucket_ts": bstart,
            "bucket_iso": _iso_from_ts(bstart),
            "count": len(vals),
        }
        if agg == "mean":
            item["value"] = round(statistics.fmean(vals), 6)
        elif agg == "sum":
            item["value"] = round(sum(vals), 6)
        elif agg == "min":
            item["value"] = round(min(vals), 6)
        elif agg == "max":
            item["value"] = round(max(vals), 6)
        elif agg == "count":
            item["value"] = len(vals)
        elif agg == "p95":
            item["value"] = round(_percentile(vals, 95), 6)
        else:
            item["open"] = round(vals[0], 6)
            item["high"] = round(max(vals), 6)
            item["low"] = round(min(vals), 6)
            item["close"] = round(vals[-1], 6)
        out_buckets.append(item)

    return {"window_seconds": window_seconds, "agg": agg, "bucket_count": len(out_buckets), "buckets": out_buckets}


def fill_gaps(points: list[Any], step_seconds: float, method: str = "linear") -> dict[str, Any]:
    """Reindex points to regular step_seconds grid and fill missing buckets."""
    if step_seconds <= 0:
        raise ValueError("step_seconds must be > 0")
    if method not in ("forward", "backward", "linear", "zero"):
        raise ValueError("method must be forward, backward, linear, or zero")
    pts = _normalize_points(points)
    bucket_map: dict[int, list[float]] = {}
    for ts, val in pts:
        idx = round(ts / step_seconds)
        bucket_map.setdefault(idx, []).append(val)
    lo_idx = min(bucket_map.keys())
    hi_idx = max(bucket_map.keys())
    if hi_idx - lo_idx > 2000:
        raise ValueError("Resulting grid exceeds 2000 buckets; choose a larger step_seconds")

    grid: list[dict[str, Any]] = []
    values: list[float | None] = []
    for idx in range(lo_idx, hi_idx + 1):
        ts = idx * step_seconds
        if idx in bucket_map:
            v: float | None = statistics.fmean(bucket_map[idx])
            grid.append({"ts": ts, "iso": _iso_from_ts(ts), "value": round(v, 6), "interpolated": False})
            values.append(v)
        else:
            grid.append({"ts": ts, "iso": _iso_from_ts(ts), "value": None, "interpolated": True})
            values.append(None)

    filled_count = sum(1 for v in values if v is None)
    if method == "zero":
        for i in range(len(values)):
            if values[i] is None:
                grid[i]["value"] = 0.0
    elif method == "forward":
        last: float | None = None
        for i, v in enumerate(values):
            if v is not None:
                last = v
            elif last is not None:
                grid[i]["value"] = round(last, 6)
    elif method == "backward":
        nxt: float | None = None
        for i in range(len(values) - 1, -1, -1):
            if values[i] is not None:
                nxt = values[i]
            elif nxt is not None:
                grid[i]["value"] = round(nxt, 6)
    else:  # linear
        known = [(i, v) for i, v in enumerate(values) if v is not None]
        for k in range(len(known) - 1):
            i1, v1 = known[k]
            i2, v2 = known[k + 1]
            span = i2 - i1
            for i in range(i1 + 1, i2):
                frac = (i - i1) / span
                grid[i]["value"] = round(v1 + frac * (v2 - v1), 6)

    return {"step_seconds": step_seconds, "method": method, "total_points": len(grid), "filled_count": filled_count, "points": grid}


def rolling_stats(points: list[Any], window: int = 3, ema_alpha: float | None = None) -> dict[str, Any]:
    """Compute trailing SMA, EMA, min/max/stdev, and deltas."""
    if window < 1 or window > 500:
        raise ValueError("window must be between 1 and 500")
    alpha = float(ema_alpha if ema_alpha is not None else (2.0 / (window + 1.0)))
    if not (0.0 < alpha <= 1.0):
        raise ValueError("ema_alpha must be in (0, 1]")
    pts = _normalize_points(points)
    out: list[dict[str, Any]] = []
    ema: float | None = None
    prev_val: float | None = None

    for idx, (ts, val) in enumerate(pts):
        win_vals = [p[1] for p in pts[max(0, idx - window + 1) : idx + 1]]
        ema = val if ema is None else (alpha * val + (1.0 - alpha) * ema)
        sd = statistics.stdev(win_vals) if len(win_vals) >= 2 else 0.0
        delta = (val - prev_val) if prev_val is not None else 0.0
        out.append({
            "ts": ts,
            "value": round(val, 6),
            "sma": round(statistics.fmean(win_vals), 6),
            "ema": round(ema, 6),
            "rolling_min": round(min(win_vals), 6),
            "rolling_max": round(max(win_vals), 6),
            "rolling_stdev": round(sd, 6),
            "delta": round(delta, 6),
        })
        prev_val = val

    return {"window": window, "ema_alpha": round(alpha, 4), "count": len(out), "series": out}


def detect_spikes(points: list[Any], method: str = "mad", threshold: float | None = None) -> dict[str, Any]:
    """Detect anomalous spikes/drops using zscore or robust MAD."""
    pts = _normalize_points(points)
    vals = [p[1] for p in pts]
    if len(vals) < 3:
        return {"method": method, "spike_count": 0, "spikes": []}
    spikes: list[dict[str, Any]] = []

    if method == "zscore":
        lim = float(threshold if threshold is not None else 2.5)
        mean = statistics.fmean(vals)
        sd = math.sqrt(statistics.pvariance(vals))
        if sd == 0:
            return {"method": method, "threshold": lim, "spike_count": 0, "spikes": []}
        for idx, (ts, val) in enumerate(pts):
            z = (val - mean) / sd
            if abs(z) > lim:
                spikes.append({"index": idx, "ts": ts, "iso": _iso_from_ts(ts), "value": val, "score": round(z, 4), "direction": "spike" if z > 0 else "drop"})
        return {"method": method, "threshold": lim, "mean": round(mean, 6), "stdev": round(sd, 6), "spike_count": len(spikes), "spikes": spikes}

    if method == "mad":
        lim = float(threshold if threshold is not None else 3.5)
        med = statistics.median(vals)
        mad = statistics.median([abs(x - med) for x in vals])
        if mad == 0:
            return {"method": method, "threshold": lim, "median": round(med, 6), "mad": 0.0, "spike_count": 0, "spikes": []}
        for idx, (ts, val) in enumerate(pts):
            mz = 0.6745 * (val - med) / mad
            if abs(mz) > lim:
                spikes.append({"index": idx, "ts": ts, "iso": _iso_from_ts(ts), "value": val, "score": round(mz, 4), "direction": "spike" if mz > 0 else "drop"})
        return {"method": method, "threshold": lim, "median": round(med, 6), "mad": round(mad, 6), "spike_count": len(spikes), "spikes": spikes}

    raise ValueError("method must be 'zscore' or 'mad'")


def series_summary(points: list[Any]) -> dict[str, Any]:
    """Summarize trend slope, extrema timestamps, spacing, and lag-1 autocorrelation."""
    pts = _normalize_points(points)
    n = len(pts)
    ts_list = [p[0] for p in pts]
    vals = [p[1] for p in pts]
    min_pt = min(pts, key=lambda p: p[1])
    max_pt = max(pts, key=lambda p: p[1])

    gaps = [ts_list[i] - ts_list[i - 1] for i in range(1, n)]
    # OLS slope per second
    slope = 0.0
    if n >= 2:
        t0 = ts_list[0]
        xs = [t - t0 for t in ts_list]
        mx = statistics.fmean(xs)
        my = statistics.fmean(vals)
        denom = sum((x - mx) ** 2 for x in xs)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, vals)) / denom if denom > 0 else 0.0

    # Lag-1 autocorrelation
    autocorr = 0.0
    if n >= 3:
        m = statistics.fmean(vals)
        var = sum((v - m) ** 2 for v in vals)
        if var > 0:
            cov1 = sum((vals[i] - m) * (vals[i - 1] - m) for i in range(1, n))
            autocorr = cov1 / var

    inc = sum(1 for i in range(1, n) if vals[i] >= vals[i - 1])
    return {
        "count": n,
        "start_ts": ts_list[0],
        "end_ts": ts_list[-1],
        "duration_seconds": round(ts_list[-1] - ts_list[0], 4),
        "mean": round(statistics.fmean(vals), 6),
        "min": {"ts": min_pt[0], "value": min_pt[1]},
        "max": {"ts": max_pt[0], "value": max_pt[1]},
        "trend_slope_per_second": round(slope, 8),
        "trend_direction": "up" if slope > 1e-9 else ("down" if slope < -1e-9 else "flat"),
        "median_gap_seconds": round(statistics.median(gaps), 4) if gaps else 0.0,
        "max_gap_seconds": round(max(gaps), 4) if gaps else 0.0,
        "lag1_autocorrelation": round(autocorr, 4),
        "non_decreasing_ratio": round(inc / (n - 1), 4) if n > 1 else 1.0,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "resample_series":
            res = resample_series(points=args["points"], window_seconds=float(args["window_seconds"]), agg=str(args.get("agg", "mean")))
        elif tool_name == "fill_gaps":
            res = fill_gaps(points=args["points"], step_seconds=float(args["step_seconds"]), method=str(args.get("method", "linear")))
        elif tool_name == "rolling_stats":
            res = rolling_stats(points=args["points"], window=int(args.get("window", 3)), ema_alpha=args.get("ema_alpha"))
        elif tool_name == "detect_spikes":
            res = detect_spikes(points=args["points"], method=str(args.get("method", "mad")), threshold=args.get("threshold"))
        elif tool_name == "series_summary":
            res = series_summary(points=args["points"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Time-series resampler & anomaly detector")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
