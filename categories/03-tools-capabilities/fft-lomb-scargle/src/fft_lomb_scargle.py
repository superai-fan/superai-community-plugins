"""Pure-Python Lomb-Scargle periodogram for unevenly-sampled time series."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-fft-lomb-scargle"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "periodogram",
        "description": "Compute normalized Lomb-Scargle power spectrum for irregular (t, y) data.",
        "input_schema": {
            "type": "object",
            "properties": {
                "times": {"type": "array"},
                "values": {"type": "array"},
                "min_freq": {"type": "number"},
                "max_freq": {"type": "number"},
                "n_freqs": {"type": "integer", "default": 200},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["times", "values"],
        },
    },
    {
        "name": "false_alarm_prob",
        "description": "Estimate false-alarm probability (FAP) for a Lomb-Scargle peak power.",
        "input_schema": {
            "type": "object",
            "properties": {
                "peak_power": {"type": "number"},
                "n_samples": {"type": "integer"},
                "n_independent": {"type": "number"},
            },
            "required": ["peak_power", "n_samples"],
        },
    },
    {
        "name": "phase_fold",
        "description": "Phase-fold irregular (t, y) series modulo a period with binned means.",
        "input_schema": {
            "type": "object",
            "properties": {
                "times": {"type": "array"},
                "values": {"type": "array"},
                "period": {"type": "number"},
                "t0": {"type": "number", "default": 0.0},
                "bins": {"type": "integer", "default": 8},
            },
            "required": ["times", "values", "period"],
        },
    },
    {
        "name": "find_dominant_period",
        "description": "Detect dominant period, FAP significance, and optional phase-folded bins.",
        "input_schema": {
            "type": "object",
            "properties": {
                "times": {"type": "array"},
                "values": {"type": "array"},
                "min_freq": {"type": "number"},
                "max_freq": {"type": "number"},
                "n_freqs": {"type": "integer", "default": 250},
                "bins": {"type": "integer", "default": 8},
            },
            "required": ["times", "values"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_series(args: dict[str, Any]) -> tuple[list[float], list[float]]:
    raw_t = args.get("times")
    raw_y = args.get("values")
    if not isinstance(raw_t, list) or not isinstance(raw_y, list):
        raise ValueError("times and values must be lists of numbers")
    if len(raw_t) < 4 or len(raw_t) != len(raw_y):
        raise ValueError("times and values must have equal length >= 4")
    t = [float(v) for v in raw_t]
    y = [float(v) for v in raw_y]
    if any(not math.isfinite(v) for v in t) or any(not math.isfinite(v) for v in y):
        raise ValueError("times and values must be finite numbers")
    if max(t) <= min(t):
        raise ValueError("times must span a positive duration")
    return t, y


def _ls_power(times: Sequence[float], y_cent: Sequence[float], var_y: float, freq: float) -> float:
    omega = 2.0 * math.pi * freq
    sin2 = 0.0
    cos2 = 0.0
    for ti in times:
        a = 2.0 * omega * ti
        sin2 += math.sin(a)
        cos2 += math.cos(a)
    tau = math.atan2(sin2, cos2) / (2.0 * omega)

    yc = 0.0
    ys = 0.0
    cc = 0.0
    ss = 0.0
    for ti, yi in zip(times, y_cent):
        phase = omega * (ti - tau)
        c = math.cos(phase)
        s = math.sin(phase)
        yc += yi * c
        ys += yi * s
        cc += c * c
        ss += s * s

    term_c = (yc * yc / cc) if cc > 1e-15 else 0.0
    term_s = (ys * ys / ss) if ss > 1e-15 else 0.0
    # Normalized Lomb-Scargle power in [0, 1] (equals 1.0 for a pure noiseless sinusoid)
    return (term_c + term_s) / (len(times) * var_y)


def _compute_periodogram(
    times: list[float], values: list[float], min_freq: float | None, max_freq: float | None, n_freqs: int
) -> tuple[list[float], list[float], float]:
    n = len(times)
    mean_y = sum(values) / n
    y_cent = [v - mean_y for v in values]
    var_y = sum(v * v for v in y_cent) / n
    if var_y <= 1e-15:
        raise ValueError("values have zero variance")

    span = max(times) - min(times)
    f_lo = float(min_freq) if min_freq is not None else (1.0 / (2.0 * span))
    avg_dt = span / max(1, n - 1)
    f_hi = float(max_freq) if max_freq is not None else (1.0 / max(2.0 * avg_dt, 1e-9))
    if f_lo <= 0 or f_hi <= f_lo:
        raise ValueError("require 0 < min_freq < max_freq")
    if n_freqs < 2 or n_freqs > 5000:
        raise ValueError("n_freqs must be between 2 and 5000")

    step = (f_hi - f_lo) / (n_freqs - 1)
    freqs = [f_lo + i * step for i in range(n_freqs)]
    powers = [_ls_power(times, y_cent, var_y, f) for f in freqs]
    # Horne-Baliunas effective independent frequencies estimate
    n_eff = max(1.0, min(float(n_freqs), -6.362 + 1.193 * n + 0.00098 * n * n))
    return freqs, powers, n_eff


def _fap_estimate(peak_power: float, n_samples: int, n_eff: float) -> float:
    # Scargle standard power Z = 0.5 * N * normalized_power
    p = max(0.0, min(1.0, peak_power))
    z_scargle = 0.5 * p * n_samples
    single_p = math.exp(-z_scargle) if z_scargle < 700.0 else 0.0
    if single_p == 0.0:
        return 0.0
    if single_p * n_eff < 1e-5:
        return min(1.0, single_p * n_eff)
    return min(1.0, max(0.0, 1.0 - (1.0 - single_p) ** n_eff))


def _fold_series(times: list[float], values: list[float], period: float, t0: float, bins: int) -> dict[str, Any]:
    if period <= 0:
        raise ValueError("period must be > 0")
    if bins < 2 or bins > 128:
        raise ValueError("bins must be between 2 and 128")
    phases = [((ti - t0) / period) % 1.0 for ti in times]
    pairs = sorted(zip(phases, values), key=lambda x: x[0])

    bucket_vals: list[list[float]] = [[] for _ in range(bins)]
    for ph, val in pairs:
        idx = min(bins - 1, int(ph * bins))
        bucket_vals[idx].append(val)

    bin_summary: list[dict[str, Any]] = []
    for i in range(bins):
        vals = bucket_vals[i]
        if vals:
            mean = sum(vals) / len(vals)
            std = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
            bin_summary.append(
                {
                    "phase_center": round((i + 0.5) / bins, 6),
                    "count": len(vals),
                    "mean": round(mean, 6),
                    "std": round(std, 6),
                }
            )
        else:
            bin_summary.append({"phase_center": round((i + 0.5) / bins, 6), "count": 0, "mean": None, "std": None})

    return {
        "period": round(period, 9),
        "t0": t0,
        "folded_points": [[round(ph, 6), round(v, 6)] for ph, v in pairs],
        "bins": bin_summary,
    }


def _find_peaks(freqs: list[float], powers: list[float], top_k: int) -> list[dict[str, float]]:
    candidates: list[tuple[float, float]] = []
    for i in range(len(powers)):
        left_ok = (i == 0) or (powers[i] >= powers[i - 1])
        right_ok = (i == len(powers) - 1) or (powers[i] >= powers[i + 1])
        if left_ok and right_ok:
            candidates.append((powers[i], freqs[i]))
    candidates.sort(key=lambda x: -x[0])
    out = []
    for pw, fr in candidates[: max(1, top_k)]:
        out.append({"freq": round(fr, 6), "period": round(1.0 / fr, 6), "power": round(pw, 6)})
    return out


def _tool_periodogram(args: dict[str, Any]) -> dict[str, Any]:
    times, values = _parse_series(args)
    n_freqs = int(args.get("n_freqs", 200))
    top_k = int(args.get("top_k", 3))
    freqs, powers, n_eff = _compute_periodogram(times, values, args.get("min_freq"), args.get("max_freq"), n_freqs)
    peaks = _find_peaks(freqs, powers, top_k)
    best_idx = max(range(len(powers)), key=lambda i: powers[i])
    return {
        "n_samples": len(times),
        "n_freqs": n_freqs,
        "n_effective_independent": round(n_eff, 4),
        "best_freq": round(freqs[best_idx], 6),
        "best_period": round(1.0 / freqs[best_idx], 6),
        "best_power": round(powers[best_idx], 6),
        "top_peaks": peaks,
        "freqs": [round(f, 6) for f in freqs],
        "powers": [round(p, 6) for p in powers],
    }


def _tool_fap(args: dict[str, Any]) -> dict[str, Any]:
    peak_power = float(args["peak_power"])
    n_samples = int(args["n_samples"])
    if n_samples < 4 or not (0.0 <= peak_power <= 1.0):
        raise ValueError("require n_samples >= 4 and peak_power in [0, 1]")
    n_eff = float(args["n_independent"]) if args.get("n_independent") is not None else max(
        1.0, -6.362 + 1.193 * n_samples + 0.00098 * n_samples * n_samples
    )
    fap = _fap_estimate(peak_power, n_samples, n_eff)
    return {
        "peak_power": round(peak_power, 6),
        "n_samples": n_samples,
        "n_independent": round(n_eff, 4),
        "fap": round(fap, 9),
        "significant_001": fap < 0.01,
        "significant_005": fap < 0.05,
    }


def _tool_phase_fold(args: dict[str, Any]) -> dict[str, Any]:
    times, values = _parse_series(args)
    period = float(args["period"])
    t0 = float(args.get("t0", 0.0))
    bins = int(args.get("bins", 8))
    return _fold_series(times, values, period, t0, bins)


def _tool_find_dominant(args: dict[str, Any]) -> dict[str, Any]:
    times, values = _parse_series(args)
    n_freqs = int(args.get("n_freqs", 250))
    bins = int(args.get("bins", 8))
    freqs, powers, n_eff = _compute_periodogram(times, values, args.get("min_freq"), args.get("max_freq"), n_freqs)
    best_idx = max(range(len(powers)), key=lambda i: powers[i])
    best_freq = freqs[best_idx]
    best_period = 1.0 / best_freq
    best_power = powers[best_idx]
    fap = _fap_estimate(best_power, len(times), n_eff)
    folded = _fold_series(times, values, best_period, times[0], bins)
    return {
        "n_samples": len(times),
        "best_freq": round(best_freq, 6),
        "best_period": round(best_period, 6),
        "best_power": round(best_power, 6),
        "fap": round(fap, 9),
        "significant_005": fap < 0.05,
        "phase_bins": folded["bins"],
    }


_DISPATCH = {
    "periodogram": _tool_periodogram,
    "false_alarm_prob": _tool_fap,
    "phase_fold": _tool_phase_fold,
    "find_dominant_period": _tool_find_dominant,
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
    except (ValueError, TypeError, KeyError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="fft_lomb_scargle")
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
