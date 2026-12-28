"""Pure-stdlib 1D Kalman filter, Holt double exponential smoothing, and Hampel despiker."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-kalman-1d-filter"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "kalman_filter_1d",
        "description": "Smooth a 1D signal using a discrete scalar Kalman filter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "q": {"type": "number"},
                "r": {"type": "number"},
                "initial_state": {"type": "number"},
                "initial_cov": {"type": "number"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "holt_smooth",
        "description": "Apply Holt double exponential smoothing with optional horizon forecast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "alpha": {"type": "number"},
                "beta": {"type": "number"},
                "forecast_steps": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "hampel_despike",
        "description": "Detect and replace isolated spikes via a rolling median/MAD Hampel filter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "window": {"type": "integer"},
                "n_sigmas": {"type": "number"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "signal_metrics",
        "description": "Compute RMSE, MAE, max error, SNR (dB), and roughness reduction between signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "array", "items": {"type": "number"}},
                "candidate": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["reference", "candidate"],
        },
    },
    {
        "name": "compare_filters",
        "description": "Run Kalman, Holt, and Hampel filters and compare quality metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "truth": {"type": "array", "items": {"type": "number"}},
                "q": {"type": "number"},
                "r": {"type": "number"},
            },
            "required": ["values"],
        },
    },
]


def _validate_signal(values: Any, name: str = "values", min_len: int = 1) -> list[float]:
    if not isinstance(values, list):
        raise ValueError(f"{name} must be a list of numbers")
    out: list[float] = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise ValueError(f"{name} contains non-finite or non-numeric entry: {v!r}")
        out.append(float(v))
    if len(out) < min_len:
        raise ValueError(f"{name} requires at least {min_len} numeric values")
    return out


def _roughness(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    diffs = [abs(vals[i] - vals[i - 1]) for i in range(1, len(vals))]
    return statistics.fmean(diffs)


def kalman_filter_1d(
    values: list[float],
    q: float = 0.05,
    r: float = 0.5,
    initial_state: float | None = None,
    initial_cov: float = 1.0,
) -> dict[str, Any]:
    """Run scalar discrete Kalman filter over a 1D measurement sequence."""
    zs = _validate_signal(values, "values", min_len=1)
    if q < 0 or r <= 0 or initial_cov < 0:
        raise ValueError("Require q >= 0, r > 0, and initial_cov >= 0")

    x = float(initial_state) if initial_state is not None else zs[0]
    p = float(initial_cov)
    smoothed: list[float] = []
    gains: list[float] = []
    covs: list[float] = []

    for z in zs:
        p_pred = p + q
        k = p_pred / (p_pred + r)
        x = x + k * (z - x)
        p = (1.0 - k) * p_pred
        smoothed.append(round(x, 6))
        gains.append(round(k, 6))
        covs.append(round(p, 6))

    return {
        "count": len(zs),
        "q": q,
        "r": r,
        "smoothed": smoothed,
        "gains": gains,
        "covariances": covs,
        "final_state": smoothed[-1],
        "final_gain": gains[-1],
    }


def holt_smooth(
    values: list[float],
    alpha: float = 0.4,
    beta: float = 0.2,
    forecast_steps: int = 0,
) -> dict[str, Any]:
    """Apply Holt linear trend double exponential smoothing."""
    zs = _validate_signal(values, "values", min_len=2)
    if not (0.0 < alpha <= 1.0) or not (0.0 <= beta <= 1.0):
        raise ValueError("Require 0 < alpha <= 1 and 0 <= beta <= 1")
    if forecast_steps < 0 or forecast_steps > 100:
        raise ValueError("forecast_steps must be between 0 and 100")

    level = zs[0]
    trend = zs[1] - zs[0]
    smoothed = [round(level, 6)]
    trends = [round(trend, 6)]

    for z in zs[1:]:
        prev_level = level
        level = alpha * z + (1.0 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1.0 - beta) * trend
        smoothed.append(round(level, 6))
        trends.append(round(trend, 6))

    forecast = [round(level + h * trend, 6) for h in range(1, forecast_steps + 1)]
    return {
        "count": len(zs),
        "alpha": alpha,
        "beta": beta,
        "smoothed": smoothed,
        "trends": trends,
        "forecast": forecast,
    }


def hampel_despike(
    values: list[float],
    window: int = 2,
    n_sigmas: float = 3.0,
) -> dict[str, Any]:
    """Detect and replace isolated spikes via rolling median and MAD."""
    zs = _validate_signal(values, "values", min_len=3)
    if window < 1 or window > 50:
        raise ValueError("window (half-width) must be between 1 and 50")
    if n_sigmas <= 0:
        raise ValueError("n_sigmas must be > 0")

    scale = 1.4826  # Consistency factor for normal distribution
    cleaned = zs[:]
    spike_indices: list[int] = []
    replacements: list[dict[str, Any]] = []

    for i in range(len(zs)):
        lo = max(0, i - window)
        hi = min(len(zs), i + window + 1)
        neighborhood = zs[lo:hi]
        med = statistics.median(neighborhood)
        mad = statistics.median([abs(x - med) for x in neighborhood])
        if mad == 0:
            if abs(zs[i] - med) > 0 and len(set(neighborhood)) == 2 and neighborhood.count(zs[i]) == 1:
                cleaned[i] = med
                spike_indices.append(i)
                replacements.append({"index": i, "original": zs[i], "replaced_with": med})
            continue
        thresh = n_sigmas * scale * mad
        if abs(zs[i] - med) > thresh:
            cleaned[i] = med
            spike_indices.append(i)
            replacements.append({"index": i, "original": zs[i], "replaced_with": round(med, 6)})

    return {
        "count": len(zs),
        "window": window,
        "n_sigmas": n_sigmas,
        "spike_count": len(spike_indices),
        "spike_indices": spike_indices,
        "replacements": replacements,
        "cleaned": [round(x, 6) for x in cleaned],
    }


def signal_metrics(reference: list[float], candidate: list[float]) -> dict[str, Any]:
    """Compute RMSE, MAE, max error, SNR (dB), and roughness reduction."""
    ref = _validate_signal(reference, "reference", min_len=1)
    cand = _validate_signal(candidate, "candidate", min_len=1)
    if len(ref) != len(cand):
        raise ValueError("reference and candidate must have equal length")
    errs = [c - r for r, c in zip(ref, cand)]
    mse = statistics.fmean(e * e for e in errs)
    rmse = math.sqrt(mse)
    mae = statistics.fmean(abs(e) for e in errs)
    max_err = max(abs(e) for e in errs)
    sig_power = statistics.fmean(r * r for r in ref)
    snr_db = (10.0 * math.log10(sig_power / mse)) if mse > 0 and sig_power > 0 else (99.99 if mse == 0 else 0.0)
    r_ref = _roughness(ref)
    r_cand = _roughness(cand)
    rough_red = ((r_ref - r_cand) / r_ref * 100.0) if r_ref > 0 else 0.0
    return {
        "count": len(ref),
        "rmse": round(rmse, 6),
        "mae": round(mae, 6),
        "max_error": round(max_err, 6),
        "snr_db": round(snr_db, 2),
        "roughness_reference": round(r_ref, 6),
        "roughness_candidate": round(r_cand, 6),
        "roughness_reduction_percent": round(rough_red, 2),
    }


def compare_filters(
    values: list[float],
    truth: list[float] | None = None,
    q: float = 0.05,
    r: float = 0.5,
) -> dict[str, Any]:
    """Run Kalman, Holt, and Hampel on values and rank by RMSE (or roughness reduction)."""
    zs = _validate_signal(values, "values", min_len=3)
    ref = _validate_signal(truth, "truth", min_len=3) if truth is not None else zs
    if len(ref) != len(zs):
        raise ValueError("truth length must match values length")

    kf = kalman_filter_1d(zs, q=q, r=r)["smoothed"]
    hl = holt_smooth(zs)["smoothed"]
    hm = hampel_despike(zs)["cleaned"]

    report = {
        "kalman": signal_metrics(ref, kf),
        "holt": signal_metrics(ref, hl),
        "hampel": signal_metrics(ref, hm),
    }
    best_key = "rmse" if truth is not None else "roughness_candidate"
    winner = min(report.keys(), key=lambda name: report[name][best_key])
    return {
        "count": len(zs),
        "compared_against": "truth" if truth is not None else "raw",
        "best_filter": winner,
        "metrics": report,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "kalman_filter_1d":
            res = kalman_filter_1d(
                values=args["values"],
                q=float(args.get("q", 0.05)),
                r=float(args.get("r", 0.5)),
                initial_state=args.get("initial_state"),
                initial_cov=float(args.get("initial_cov", 1.0)),
            )
        elif tool_name == "holt_smooth":
            res = holt_smooth(
                values=args["values"],
                alpha=float(args.get("alpha", 0.4)),
                beta=float(args.get("beta", 0.2)),
                forecast_steps=int(args.get("forecast_steps", 0)),
            )
        elif tool_name == "hampel_despike":
            res = hampel_despike(
                values=args["values"],
                window=int(args.get("window", 2)),
                n_sigmas=float(args.get("n_sigmas", 3.0)),
            )
        elif tool_name == "signal_metrics":
            res = signal_metrics(reference=args["reference"], candidate=args["candidate"])
        elif tool_name == "compare_filters":
            res = compare_filters(
                values=args["values"],
                truth=args.get("truth"),
                q=float(args.get("q", 0.05)),
                r=float(args.get("r", 0.5)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="1D Kalman & signal smoothing kit")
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
