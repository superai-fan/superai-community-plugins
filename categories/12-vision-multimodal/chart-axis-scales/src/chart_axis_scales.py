"""Pure-math chart axis scale, tick, binning, label thinning, and banking toolkit."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-chart-axis-scales"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "linear_ticks",
        "description": "Compute Heckbert nice linear axis bounds, step, and ticks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lo": {"type": "number"},
                "hi": {"type": "number"},
                "target_ticks": {"type": "integer"},
                "include_zero": {"type": "boolean"},
            },
            "required": ["lo", "hi"],
        },
    },
    {
        "name": "nonlinear_ticks",
        "description": "Compute log10, symlog, or sqrt scale ticks and normalized [0, 1] positions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lo": {"type": "number"},
                "hi": {"type": "number"},
                "scale": {"type": "string", "enum": ["log10", "symlog", "sqrt"]},
                "linthresh": {"type": "number"},
            },
            "required": ["lo", "hi", "scale"],
        },
    },
    {
        "name": "compute_histogram_bins",
        "description": "Compute histogram bin edges, counts, and densities using statistical rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "method": {"type": "string", "enum": ["sturges", "scott", "freedman_diaconis", "equal_width", "quantile"]},
                "bins": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "thin_labels",
        "description": "Select a non-overlapping subset of axis labels within a pixel width budget.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array", "items": {"type": "string"}},
                "axis_px": {"type": "number"},
                "char_px": {"type": "number"},
                "min_gap_px": {"type": "number"},
                "keep_ends": {"type": "boolean"},
            },
            "required": ["labels", "axis_px"],
        },
    },
    {
        "name": "compute_banking_aspect",
        "description": "Compute Cleveland's banking-to-45-degrees optimal aspect ratio for a series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "y_values": {"type": "array", "items": {"type": "number"}},
                "x_values": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["y_values"],
        },
    },
]


def _finite(val: Any, name: str) -> float:
    if isinstance(val, bool):
        raise ValueError(f"{name} must be numeric")
    num = float(val)
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite")
    return num


def _nice_num(val: float, round_val: bool) -> float:
    if val <= 0:
        return 1.0
    exp = math.floor(math.log10(val))
    frac = val / (10.0 ** exp)
    if round_val:
        nf = 1.0 if frac < 1.5 else 2.0 if frac < 3.0 else 5.0 if frac < 7.0 else 10.0
    else:
        nf = 1.0 if frac <= 1.0 else 2.0 if frac <= 2.0 else 5.0 if frac <= 5.0 else 10.0
    return nf * (10.0 ** exp)


def linear_ticks(
    lo: float,
    hi: float,
    target_ticks: int = 6,
    include_zero: bool = False,
) -> dict[str, Any]:
    """Compute Heckbert nice linear axis bounds, step, and ticks."""
    a = _finite(lo, "lo")
    b = _finite(hi, "hi")
    if a > b:
        a, b = b, a
    if include_zero:
        a = min(a, 0.0)
        b = max(b, 0.0)
    if math.isclose(a, b, abs_tol=1e-12):
        a -= 1.0
        b += 1.0
    n_target = max(2, min(25, int(target_ticks)))
    span = _nice_num(b - a, False)
    step = _nice_num(span / (n_target - 1), True)
    nice_lo = math.floor(a / step) * step
    nice_hi = math.ceil(b / step) * step
    ticks: list[float] = []
    cur = nice_lo
    guard = 0
    while cur <= nice_hi + step * 1e-6 and guard < 128:
        ticks.append(0.0 if abs(cur) < step * 1e-9 else round(cur, 10))
        cur += step
        guard += 1
    return {
        "scale": "linear",
        "min": ticks[0],
        "max": ticks[-1],
        "step": round(step, 10),
        "tick_count": len(ticks),
        "ticks": ticks,
    }


def nonlinear_ticks(
    lo: float,
    hi: float,
    scale: str = "log10",
    linthresh: float = 1.0,
) -> dict[str, Any]:
    """Compute ticks and normalized positions for log10, symlog, or sqrt scales."""
    a = _finite(lo, "lo")
    b = _finite(hi, "hi")
    if a >= b:
        raise ValueError("hi must be strictly greater than lo")

    if scale == "log10":
        if a <= 0 or b <= 0:
            raise ValueError("log10 scale requires strictly positive bounds")
        e_lo = math.floor(math.log10(a))
        e_hi = math.ceil(math.log10(b))
        raw = [round(10.0 ** e, 10) for e in range(e_lo, e_hi + 1)]
        norm_fn = lambda v: (math.log10(v) - e_lo) / max(1e-12, e_hi - e_lo)
        ticks = [{"value": t, "pos": round(norm_fn(t), 4)} for t in raw]
        return {"scale": "log10", "min": raw[0], "max": raw[-1], "ticks": ticks}

    if scale == "symlog":
        lt = _finite(linthresh, "linthresh")
        if lt <= 0:
            raise ValueError("linthresh must be > 0")

        def sym_t(v: float) -> float:
            if abs(v) <= lt:
                return v / lt
            return math.copysign(1.0 + math.log10(abs(v) / lt), v)

        vals_set: set[float] = {0.0}
        if a <= -lt:
            e_neg = math.ceil(math.log10(abs(a) / lt))
            for e in range(0, e_neg + 1):
                vals_set.add(-round(lt * (10.0 ** e), 10))
        if b >= lt:
            e_pos = math.ceil(math.log10(b / lt))
            for e in range(0, e_pos + 1):
                vals_set.add(round(lt * (10.0 ** e), 10))
        raw = sorted(v for v in vals_set if a * 1.05 - lt <= v <= b * 1.05 + lt)
        if len(raw) < 2:
            raw = [round(a, 6), 0.0, round(b, 6)]
            raw = sorted(set(raw))
        ta, tb = sym_t(raw[0]), sym_t(raw[-1])
        ticks = [{"value": v, "pos": round((sym_t(v) - ta) / max(1e-12, tb - ta), 4)} for v in raw]
        return {"scale": "symlog", "linthresh": lt, "min": raw[0], "max": raw[-1], "ticks": ticks}

    if scale == "sqrt":
        if a < 0:
            raise ValueError("sqrt scale requires non-negative lower bound")
        lin = linear_ticks(a, b, target_ticks=6, include_zero=(a == 0))
        sa, sb = math.sqrt(lin["min"]), math.sqrt(lin["max"])
        ticks = [{"value": v, "pos": round((math.sqrt(max(0.0, v)) - sa) / max(1e-12, sb - sa), 4)} for v in lin["ticks"]]
        return {"scale": "sqrt", "min": lin["min"], "max": lin["max"], "ticks": ticks}

    raise ValueError("scale must be 'log10', 'symlog', or 'sqrt'")


def _quantile(sorted_vals: list[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    return sorted_vals[lo] * (1.0 - (pos - lo)) + sorted_vals[hi] * (pos - lo)


def compute_histogram_bins(
    values: list[float],
    method: str = "sturges",
    bins: int | None = None,
) -> dict[str, Any]:
    """Bin numeric data into histogram edges, counts, and densities."""
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list")
    nums = sorted(_finite(v, "values") for v in values)
    n = len(nums)
    lo, hi = nums[0], nums[-1]
    if math.isclose(lo, hi, abs_tol=1e-12):
        return {
            "method": method,
            "bin_count": 1,
            "edges": [round(lo - 0.5, 6), round(hi + 0.5, 6)],
            "counts": [n],
            "densities": [1.0],
        }

    if bins is not None:
        k = max(1, min(100, int(bins)))
    elif method == "sturges":
        k = max(1, int(math.ceil(math.log2(n) + 1.0)))
    elif method == "scott":
        sd = statistics.pstdev(nums)
        bw = (3.5 * sd) / (n ** (1.0 / 3.0)) if sd > 1e-12 else (hi - lo)
        k = max(1, min(100, int(math.ceil((hi - lo) / max(bw, 1e-12)))))
    elif method == "freedman_diaconis":
        iqr = _quantile(nums, 0.75) - _quantile(nums, 0.25)
        bw = (2.0 * iqr) / (n ** (1.0 / 3.0)) if iqr > 1e-12 else (hi - lo) / max(1, int(math.ceil(math.log2(n) + 1.0)))
        k = max(1, min(100, int(math.ceil((hi - lo) / max(bw, 1e-12)))))
    elif method in ("equal_width", "quantile"):
        k = max(1, min(100, int(math.ceil(math.sqrt(n)))))
    else:
        raise ValueError("method must be sturges, scott, freedman_diaconis, equal_width, or quantile")

    if method == "quantile":
        edges = [round(_quantile(nums, i / k), 6) for i in range(k + 1)]
        edges = sorted(set(edges))
        if len(edges) < 2:
            edges = [lo, hi]
        k = len(edges) - 1
    else:
        step = (hi - lo) / k
        edges = [round(lo + i * step, 6) for i in range(k + 1)]
        edges[0] = lo
        edges[-1] = hi

    counts = [0] * k
    for v in nums:
        placed = False
        for i in range(k):
            is_last = i == k - 1
            if (edges[i] <= v <= edges[i + 1]) if is_last else (edges[i] <= v < edges[i + 1]):
                counts[i] += 1
                placed = True
                break
        if not placed:
            counts[-1] += 1
    densities = [
        round((counts[i] / n) / max(1e-12, edges[i + 1] - edges[i]), 6)
        for i in range(k)
    ]
    return {
        "method": method,
        "bin_count": k,
        "edges": edges,
        "counts": counts,
        "densities": densities,
    }


def thin_labels(
    labels: list[str],
    axis_px: float,
    char_px: float = 7.0,
    min_gap_px: float = 8.0,
    keep_ends: bool = True,
) -> dict[str, Any]:
    """Select non-overlapping tick labels within a pixel width budget."""
    if not isinstance(labels, list) or not labels:
        raise ValueError("labels must be a non-empty list")
    width_px = _finite(axis_px, "axis_px")
    if width_px <= 0:
        raise ValueError("axis_px must be > 0")
    strs = [str(lb) for lb in labels]
    n = len(strs)
    if n == 1:
        return {"original_count": 1, "kept_count": 1, "stride": 1, "kept_indices": [0], "kept_labels": strs}

    max_lbl_w = max(len(s) * float(char_px) for s in strs)
    slot_w = max_lbl_w + float(min_gap_px)
    max_fit = max(2 if keep_ends else 1, int(math.floor(width_px / max(1.0, slot_w))) + 1)
    stride = max(1, int(math.ceil(n / max_fit)))
    indices = list(range(0, n, stride))
    if keep_ends and indices[-1] != n - 1:
        if len(indices) >= 2 and ((n - 1 - indices[-1]) * (width_px / (n - 1))) < slot_w:
            indices[-1] = n - 1
        else:
            indices.append(n - 1)
    return {
        "original_count": n,
        "kept_count": len(indices),
        "stride": stride,
        "kept_indices": indices,
        "kept_labels": [strs[i] for i in indices],
    }


def compute_banking_aspect(
    y_values: list[float],
    x_values: list[float] | None = None,
) -> dict[str, Any]:
    """Compute Cleveland's banking-to-45-degrees optimal aspect ratio (width/height)."""
    if not isinstance(y_values, list) or len(y_values) < 2:
        raise ValueError("y_values must contain at least 2 numeric points")
    ys = [_finite(v, "y_values") for v in y_values]
    xs = [_finite(v, "x_values") for v in x_values] if x_values is not None else [float(i) for i in range(len(ys))]
    if len(xs) != len(ys):
        raise ValueError("x_values and y_values must have equal length")

    dx_span = max(xs) - min(xs)
    dy_span = max(ys) - min(ys)
    if dx_span <= 1e-12 or dy_span <= 1e-12:
        return {"aspect_ratio": 1.618, "recommended_width": 640, "recommended_height": 396, "median_norm_slope": 0.0}

    norm_slopes: list[float] = []
    for i in range(len(ys) - 1):
        ndx = abs(xs[i + 1] - xs[i]) / dx_span
        ndy = abs(ys[i + 1] - ys[i]) / dy_span
        if ndx > 1e-12 and ndy > 1e-12:
            norm_slopes.append(ndy / ndx)
    if not norm_slopes:
        return {"aspect_ratio": 1.618, "recommended_width": 640, "recommended_height": 396, "median_norm_slope": 0.0}
    med_slope = statistics.median(norm_slopes)
    # Clamp practical chart aspect ratios between 0.8 and 4.0.
    raw_aspect = max(0.8, min(4.0, med_slope))
    rec_w = 680
    rec_h = int(round(rec_w / raw_aspect))
    return {
        "aspect_ratio": round(raw_aspect, 3),
        "recommended_width": rec_w,
        "recommended_height": rec_h,
        "median_norm_slope": round(med_slope, 4),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "linear_ticks":
            res = linear_ticks(
                payload["lo"],
                payload["hi"],
                target_ticks=int(payload.get("target_ticks", 6)),
                include_zero=bool(payload.get("include_zero", False)),
            )
        elif name == "nonlinear_ticks":
            res = nonlinear_ticks(
                payload["lo"],
                payload["hi"],
                scale=str(payload["scale"]),
                linthresh=float(payload.get("linthresh", 1.0)),
            )
        elif name == "compute_histogram_bins":
            res = compute_histogram_bins(
                payload["values"],
                method=str(payload.get("method", "sturges")),
                bins=payload.get("bins"),
            )
        elif name == "thin_labels":
            res = thin_labels(
                payload["labels"],
                axis_px=payload["axis_px"],
                char_px=float(payload.get("char_px", 7.0)),
                min_gap_px=float(payload.get("min_gap_px", 8.0)),
                keep_ends=bool(payload.get("keep_ends", True)),
            )
        elif name == "compute_banking_aspect":
            res = compute_banking_aspect(payload["y_values"], x_values=payload.get("x_values"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Chart axis scales, ticks, and binning toolkit")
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
