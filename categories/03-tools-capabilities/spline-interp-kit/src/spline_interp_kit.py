"""Pure-Python 1D spline interpolation, differentiation, and integration kit."""

from __future__ import annotations

import argparse
import bisect
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-spline-interp-kit"

# Each piecewise cubic segment on [x_i, x_{i+1}] is stored as (a, b, c, d):
# S_i(t) = a + b*t + c*t^2 + d*t^3, where t = x - x_i.
CubicSeg = tuple[float, float, float, float]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "fit_cubic_spline",
        "description": "Fit natural or clamped cubic spline and evaluate values and derivatives.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "array", "description": "Strictly increasing x coordinates."},
                "y": {"type": "array", "description": "Function values at x."},
                "bc": {"type": "string", "enum": ["natural", "clamped"], "default": "natural"},
                "dy0": {"type": "number", "default": 0.0},
                "dyn": {"type": "number", "default": 0.0},
                "queries": {"type": "array", "default": []},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "eval_pchip",
        "description": "Evaluate monotone shape-preserving PCHIP interpolation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "array"},
                "y": {"type": "array"},
                "queries": {"type": "array"},
            },
            "required": ["x", "y", "queries"],
        },
    },
    {
        "name": "eval_catmull_rom",
        "description": "Evaluate Catmull-Rom spline with configurable tension (0=standard).",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "array"},
                "y": {"type": "array"},
                "queries": {"type": "array"},
                "tension": {"type": "number", "default": 0.0},
            },
            "required": ["x", "y", "queries"],
        },
    },
    {
        "name": "resample_curve",
        "description": "Uniformly resample curve onto n points using linear/cubic/pchip/catmull_rom.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "array"},
                "y": {"type": "array"},
                "samples": {"type": "integer", "default": 11},
                "method": {
                    "type": "string",
                    "enum": ["linear", "cubic", "pchip", "catmull_rom"],
                    "default": "cubic",
                },
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "integrate_spline",
        "description": "Compute definite integral over [a, b] and derivative summary.",
        "input_schema": {
            "type": "object",
            "properties": {
                "x": {"type": "array"},
                "y": {"type": "array"},
                "method": {
                    "type": "string",
                    "enum": ["linear", "cubic", "pchip", "catmull_rom"],
                    "default": "cubic",
                },
                "a": {"type": "number"},
                "b": {"type": "number"},
            },
            "required": ["x", "y"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_float_list(raw: Any, label: str, min_len: int = 0) -> list[float]:
    if not isinstance(raw, list) or len(raw) < min_len:
        raise ValueError(f"{label} must be a list of at least {min_len} numbers")
    out: list[float] = []
    for idx, val in enumerate(raw):
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise ValueError(f"{label}[{idx}] must be numeric")
        fv = float(val)
        if not math.isfinite(fv):
            raise ValueError(f"{label}[{idx}] must be finite")
        out.append(fv)
    return out


def _validate_xy(args: dict[str, Any], min_pts: int = 2) -> tuple[list[float], list[float]]:
    xs = _parse_float_list(args.get("x"), "x", min_pts)
    ys = _parse_float_list(args.get("y"), "y", min_pts)
    if len(xs) != len(ys):
        raise ValueError("x and y must have the same length")
    for i in range(len(xs) - 1):
        if xs[i + 1] <= xs[i]:
            raise ValueError("x coordinates must be strictly increasing")
    return xs, ys


def _solve_tridiagonal(lower: list[float], diag: list[float], upper: list[float], rhs: list[float]) -> list[float]:
    n = len(diag)
    c_prime = [0.0] * n
    d_prime = [0.0] * n
    c_prime[0] = upper[0] / diag[0] if n > 1 else 0.0
    d_prime[0] = rhs[0] / diag[0]
    for i in range(1, n):
        denom = diag[i] - lower[i] * c_prime[i - 1]
        if abs(denom) < 1e-15:
            raise ValueError("singular tridiagonal system")
        c_prime[i] = upper[i] / denom if i < n - 1 else 0.0
        d_prime[i] = (rhs[i] - lower[i] * d_prime[i - 1]) / denom
    sol = [0.0] * n
    sol[-1] = d_prime[-1]
    for i in range(n - 2, -1, -1):
        sol[i] = d_prime[i] - c_prime[i] * sol[i + 1]
    return sol


def _build_cubic_segments(
    xs: Sequence[float],
    ys: Sequence[float],
    bc: str = "natural",
    dy0: float = 0.0,
    dyn: float = 0.0,
) -> list[CubicSeg]:
    n = len(xs)
    if n == 2:
        h = xs[1] - xs[0]
        slope = (ys[1] - ys[0]) / h
        if bc == "clamped":
            return _hermite_segments(xs, ys, [dy0, dyn])
        return [(ys[0], slope, 0.0, 0.0)]

    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    lower = [0.0] * n
    diag = [0.0] * n
    upper = [0.0] * n
    rhs = [0.0] * n

    if bc == "natural":
        diag[0] = 1.0
        diag[-1] = 1.0
    elif bc == "clamped":
        diag[0] = 2.0 * h[0]
        upper[0] = h[0]
        rhs[0] = 3.0 * ((ys[1] - ys[0]) / h[0] - dy0)
        lower[-1] = h[-1]
        diag[-1] = 2.0 * h[-1]
        rhs[-1] = 3.0 * (dyn - (ys[-1] - ys[-2]) / h[-1])
    else:
        raise ValueError("bc must be 'natural' or 'clamped'")

    for i in range(1, n - 1):
        lower[i] = h[i - 1]
        diag[i] = 2.0 * (h[i - 1] + h[i])
        upper[i] = h[i]
        rhs[i] = 3.0 * ((ys[i + 1] - ys[i]) / h[i] - (ys[i] - ys[i - 1]) / h[i - 1])

    c_vals = _solve_tridiagonal(lower, diag, upper, rhs)
    segs: list[CubicSeg] = []
    for i in range(n - 1):
        a = ys[i]
        b = (ys[i + 1] - ys[i]) / h[i] - h[i] * (2.0 * c_vals[i] + c_vals[i + 1]) / 3.0
        c = c_vals[i]
        d = (c_vals[i + 1] - c_vals[i]) / (3.0 * h[i])
        segs.append((a, b, c, d))
    return segs


def _hermite_segments(xs: Sequence[float], ys: Sequence[float], derivs: Sequence[float]) -> list[CubicSeg]:
    segs: list[CubicSeg] = []
    for i in range(len(xs) - 1):
        h = xs[i + 1] - xs[i]
        y0, y1 = ys[i], ys[i + 1]
        m0, m1 = derivs[i], derivs[i + 1]
        slope = (y1 - y0) / h
        a = y0
        b = m0
        c = (3.0 * slope - 2.0 * m0 - m1) / h
        d = (m0 + m1 - 2.0 * slope) / (h * h)
        segs.append((a, b, c, d))
    return segs


def _build_pchip_segments(xs: Sequence[float], ys: Sequence[float]) -> list[CubicSeg]:
    n = len(xs)
    if n == 2:
        slope = (ys[1] - ys[0]) / (xs[1] - xs[0])
        return [(ys[0], slope, 0.0, 0.0)]
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    delta = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    d = [0.0] * n

    for i in range(1, n - 1):
        if delta[i - 1] * delta[i] > 0.0:
            w1 = 2.0 * h[i] + h[i - 1]
            w2 = h[i] + 2.0 * h[i - 1]
            d[i] = (w1 + w2) / (w1 / delta[i - 1] + w2 / delta[i])

    def _edge_slope(h0: float, h1: float, d0: float, d1: float) -> float:
        slope = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if slope * d0 <= 0.0:
            return 0.0
        if (d0 * d1 < 0.0) and abs(slope) > abs(3.0 * d0):
            return 3.0 * d0
        return slope

    d[0] = _edge_slope(h[0], h[1], delta[0], delta[1])
    d[-1] = _edge_slope(h[-1], h[-2], delta[-1], delta[-2])
    return _hermite_segments(xs, ys, d)


def _build_catmull_rom_segments(
    xs: Sequence[float], ys: Sequence[float], tension: float = 0.0
) -> list[CubicSeg]:
    if not (-1.0 <= tension <= 1.0):
        raise ValueError("tension must be between -1 and 1")
    n = len(xs)
    if n == 2:
        slope = (ys[1] - ys[0]) / (xs[1] - xs[0])
        return [(ys[0], slope, 0.0, 0.0)]
    scale = 1.0 - tension
    derivs = [0.0] * n
    derivs[0] = scale * (ys[1] - ys[0]) / (xs[1] - xs[0])
    derivs[-1] = scale * (ys[-1] - ys[-2]) / (xs[-1] - xs[-2])
    for i in range(1, n - 1):
        derivs[i] = scale * (ys[i + 1] - ys[i - 1]) / (xs[i + 1] - xs[i - 1])
    return _hermite_segments(xs, ys, derivs)


def _build_linear_segments(xs: Sequence[float], ys: Sequence[float]) -> list[CubicSeg]:
    return [
        (ys[i], (ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]), 0.0, 0.0)
        for i in range(len(xs) - 1)
    ]


def _build_segments(method: str, xs: Sequence[float], ys: Sequence[float], **opts: Any) -> list[CubicSeg]:
    if method == "linear":
        return _build_linear_segments(xs, ys)
    if method == "cubic":
        return _build_cubic_segments(xs, ys, bc=opts.get("bc", "natural"), dy0=opts.get("dy0", 0.0), dyn=opts.get("dyn", 0.0))
    if method == "pchip":
        return _build_pchip_segments(xs, ys)
    if method == "catmull_rom":
        return _build_catmull_rom_segments(xs, ys, tension=float(opts.get("tension", 0.0)))
    raise ValueError(f"unsupported method: {method}")


def _locate_segment(xs: Sequence[float], q: float) -> int:
    if q < xs[0] or q > xs[-1]:
        raise ValueError(f"query {q} is outside interpolation domain [{xs[0]}, {xs[-1]}]")
    if q == xs[-1]:
        return len(xs) - 2
    idx = bisect.bisect_right(xs, q) - 1
    return max(0, min(len(xs) - 2, idx))


def _eval_seg(seg: CubicSeg, t: float) -> tuple[float, float, float]:
    a, b, c, d = seg
    val = a + t * (b + t * (c + t * d))
    d1 = b + t * (2.0 * c + 3.0 * d * t)
    d2 = 2.0 * c + 6.0 * d * t
    return (val, d1, d2)


def _antiderivative(seg: CubicSeg, t: float) -> float:
    a, b, c, d = seg
    return t * (a + t * (0.5 * b + t * (c / 3.0 + 0.25 * d * t)))


def _integrate_range(xs: Sequence[float], segs: Sequence[CubicSeg], a: float, b: float) -> float:
    sign = 1.0
    if a > b:
        a, b = b, a
        sign = -1.0
    if a < xs[0] or b > xs[-1]:
        raise ValueError(f"integration bounds [{a}, {b}] exceed domain [{xs[0]}, {xs[-1]}]")
    if a == b:
        return 0.0
    i_start = _locate_segment(xs, a)
    i_end = _locate_segment(xs, b)
    total = 0.0
    for i in range(i_start, i_end + 1):
        left = max(a, xs[i]) - xs[i]
        right = min(b, xs[i + 1]) - xs[i]
        total += _antiderivative(segs[i], right) - _antiderivative(segs[i], left)
    return sign * total


def _tool_fit_cubic_spline(args: dict[str, Any]) -> dict[str, Any]:
    xs, ys = _validate_xy(args, min_pts=2)
    bc = str(args.get("bc", "natural"))
    dy0 = float(args.get("dy0", 0.0))
    dyn = float(args.get("dyn", 0.0))
    queries = _parse_float_list(args.get("queries", []), "queries", min_len=0)
    segs = _build_cubic_segments(xs, ys, bc=bc, dy0=dy0, dyn=dyn)
    evals = []
    for q in queries:
        idx = _locate_segment(xs, q)
        val, d1, d2 = _eval_seg(segs[idx], q - xs[idx])
        evals.append({"x": round(q, 9), "y": round(val, 9), "dy": round(d1, 9), "d2y": round(d2, 9)})
    return {
        "bc": bc,
        "segment_count": len(segs),
        "domain": [xs[0], xs[-1]],
        "segments": [[round(c, 9) for c in seg] for seg in segs],
        "total_integral": round(_integrate_range(xs, segs, xs[0], xs[-1]), 9),
        "evaluations": evals,
    }


def _tool_eval_pchip(args: dict[str, Any]) -> dict[str, Any]:
    xs, ys = _validate_xy(args, min_pts=2)
    queries = _parse_float_list(args.get("queries"), "queries", min_len=1)
    segs = _build_pchip_segments(xs, ys)
    evals = []
    for q in queries:
        idx = _locate_segment(xs, q)
        val, d1, d2 = _eval_seg(segs[idx], q - xs[idx])
        evals.append({"x": round(q, 9), "y": round(val, 9), "dy": round(d1, 9), "d2y": round(d2, 9)})
    return {
        "method": "pchip",
        "segment_count": len(segs),
        "total_integral": round(_integrate_range(xs, segs, xs[0], xs[-1]), 9),
        "evaluations": evals,
    }


def _tool_eval_catmull_rom(args: dict[str, Any]) -> dict[str, Any]:
    xs, ys = _validate_xy(args, min_pts=2)
    queries = _parse_float_list(args.get("queries"), "queries", min_len=1)
    tension = float(args.get("tension", 0.0))
    segs = _build_catmull_rom_segments(xs, ys, tension=tension)
    evals = []
    for q in queries:
        idx = _locate_segment(xs, q)
        val, d1, d2 = _eval_seg(segs[idx], q - xs[idx])
        evals.append({"x": round(q, 9), "y": round(val, 9), "dy": round(d1, 9), "d2y": round(d2, 9)})
    return {
        "method": "catmull_rom",
        "tension": tension,
        "segment_count": len(segs),
        "evaluations": evals,
    }


def _tool_resample_curve(args: dict[str, Any]) -> dict[str, Any]:
    xs, ys = _validate_xy(args, min_pts=2)
    samples = args.get("samples", 11)
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 2:
        raise ValueError("samples must be an integer >= 2")
    method = str(args.get("method", "cubic"))
    segs = _build_segments(method, xs, ys)
    x0, x1 = xs[0], xs[-1]
    step = (x1 - x0) / (samples - 1)
    out_x: list[float] = []
    out_y: list[float] = []
    for i in range(samples):
        xq = x1 if i == samples - 1 else x0 + i * step
        idx = _locate_segment(xs, xq)
        val, _, _ = _eval_seg(segs[idx], xq - xs[idx])
        out_x.append(round(xq, 9))
        out_y.append(round(val, 9))
    return {
        "method": method,
        "sample_count": samples,
        "x": out_x,
        "y": out_y,
        "integral": round(_integrate_range(xs, segs, x0, x1), 9),
    }


def _tool_integrate_spline(args: dict[str, Any]) -> dict[str, Any]:
    xs, ys = _validate_xy(args, min_pts=2)
    method = str(args.get("method", "cubic"))
    a = float(args.get("a", xs[0]))
    b = float(args.get("b", xs[-1]))
    segs = _build_segments(method, xs, ys)
    integral = _integrate_range(xs, segs, a, b)
    i_a = _locate_segment(xs, min(max(a, xs[0]), xs[-1]))
    i_b = _locate_segment(xs, min(max(b, xs[0]), xs[-1]))
    _, da, _ = _eval_seg(segs[i_a], a - xs[i_a])
    _, db, _ = _eval_seg(segs[i_b], b - xs[i_b])
    return {
        "method": method,
        "a": round(a, 9),
        "b": round(b, 9),
        "integral": round(integral, 9),
        "average_value": round(integral / (b - a), 9) if b != a else round(_eval_seg(segs[i_a], a - xs[i_a])[0], 9),
        "dy_at_a": round(da, 9),
        "dy_at_b": round(db, 9),
    }


_DISPATCH = {
    "fit_cubic_spline": _tool_fit_cubic_spline,
    "eval_pchip": _tool_eval_pchip,
    "eval_catmull_rom": _tool_eval_catmull_rom,
    "resample_curve": _tool_resample_curve,
    "integrate_spline": _tool_integrate_spline,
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
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="spline_interp_kit")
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
