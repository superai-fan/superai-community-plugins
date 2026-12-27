"""Pure-Python 1D DSP filters: FIR, IIR, Savitzky-Golay, freq response, resampling."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-dsp-wave-filters"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_fir",
        "description": "Convolve signal with a custom FIR kernel or moving-average/Hann window.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "kernel": {"type": "array"},
                "window_type": {"type": "string", "enum": ["boxcar", "hann"], "default": "boxcar"},
                "window_size": {"type": "integer", "default": 3},
                "mode": {"type": "string", "enum": ["full", "same", "valid"], "default": "same"},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "apply_iir",
        "description": "Apply rational IIR filter (b, a) or 1st-order lowpass/highpass.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "b": {"type": "array"},
                "a": {"type": "array"},
                "preset": {"type": "string", "enum": ["lowpass", "highpass"]},
                "alpha": {"type": "number", "default": 0.2},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "smooth_savgol",
        "description": "Smooth a 1D signal using a Savitzky-Golay polynomial filter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "window": {"type": "integer", "default": 5},
                "poly_order": {"type": "integer", "default": 2},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "freq_response",
        "description": "Compute magnitude (linear/dB) and phase response of FIR/IIR coefficients.",
        "input_schema": {
            "type": "object",
            "properties": {
                "b": {"type": "array"},
                "a": {"type": "array", "default": [1.0]},
                "n_bins": {"type": "integer", "default": 17},
            },
            "required": ["b"],
        },
    },
    {
        "name": "resample_linear",
        "description": "Linearly resample a 1D signal to target_length or rate ratio.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "target_length": {"type": "integer"},
                "src_rate": {"type": "number"},
                "dst_rate": {"type": "number"},
            },
            "required": ["signal"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_floats(raw: Any, label: str, min_len: int = 1) -> list[float]:
    if not isinstance(raw, list) or len(raw) < min_len:
        raise ValueError(f"{label} must be a list of at least {min_len} numbers")
    out: list[float] = []
    for i, x in enumerate(raw):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError(f"{label}[{i}] must be numeric")
        fv = float(x)
        if not math.isfinite(fv):
            raise ValueError(f"{label}[{i}] must be finite")
        out.append(fv)
    return out


def _convolve(sig: Sequence[float], ker: Sequence[float], mode: str = "same") -> list[float]:
    n, m = len(sig), len(ker)
    full = [0.0] * (n + m - 1)
    for i in range(n):
        si = sig[i]
        for j in range(m):
            full[i + j] += si * ker[j]
    if mode == "full":
        return full
    if mode == "same":
        start = (m - 1) // 2
        return full[start : start + n]
    if mode == "valid":
        if n < m:
            raise ValueError("signal length must be >= kernel length for mode='valid'")
        return full[m - 1 : n]
    raise ValueError("mode must be 'full', 'same', or 'valid'")


def _solve_linear(mat: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    aug = [mat[i][:] + [rhs[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-14:
            raise ValueError("singular normal matrix")
        if piv != col:
            aug[col], aug[piv] = aug[piv], aug[col]
        d = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= d
        for r in range(n):
            if r == col:
                continue
            f = aug[r][col]
            for j in range(col, n + 1):
                aug[r][j] -= f * aug[col][j]
    return [aug[i][n] for i in range(n)]


def _savgol_coeffs(window: int, poly_order: int) -> list[float]:
    half = window // 2
    p = poly_order + 1
    # Build A^T A and A^T e_0 where rows of A are [k^0, k^1, ..., k^poly_order]
    ata = [[0.0] * p for _ in range(p)]
    for k in range(-half, half + 1):
        pows = [float(k**d) for d in range(p)]
        for i in range(p):
            for j in range(p):
                ata[i][j] += pows[i] * pows[j]
    # Solve (A^T A) c = e_0, then coeff_k = sum_d c_d * k^d
    e0 = [1.0] + [0.0] * (p - 1)
    weights_poly = _solve_linear(ata, e0)
    coeffs: list[float] = []
    for k in range(-half, half + 1):
        coeffs.append(sum(weights_poly[d] * (k**d) for d in range(p)))
    return coeffs


def _make_window_kernel(w_type: str, size: int) -> list[float]:
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValueError("window_size must be a positive integer")
    if w_type == "boxcar":
        return [1.0 / size] * size
    if w_type == "hann":
        if size == 1:
            return [1.0]
        raw = [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (size - 1))) for i in range(size)]
        total = sum(raw)
        return [v / total for v in raw]
    raise ValueError("window_type must be 'boxcar' or 'hann'")


def _signal_stats(sig: Sequence[float]) -> dict[str, float]:
    n = len(sig)
    mean = sum(sig) / n
    rms = math.sqrt(sum(v * v for v in sig) / n)
    return {
        "mean": round(mean, 9),
        "rms": round(rms, 9),
        "min": round(min(sig), 9),
        "max": round(max(sig), 9),
    }


def _tool_apply_fir(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_floats(args.get("signal"), "signal", min_len=1)
    mode = str(args.get("mode", "same"))
    if args.get("kernel") is not None:
        ker = _parse_floats(args["kernel"], "kernel", min_len=1)
    else:
        ker = _make_window_kernel(str(args.get("window_type", "boxcar")), args.get("window_size", 3))
    out = _convolve(sig, ker, mode=mode)
    return {
        "mode": mode,
        "input_length": len(sig),
        "output_length": len(out),
        "kernel": [round(v, 9) for v in ker],
        "output": [round(v, 9) for v in out],
        "stats": _signal_stats(out),
    }


def _tool_apply_iir(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_floats(args.get("signal"), "signal", min_len=1)
    preset = args.get("preset")
    if preset is not None:
        alpha = float(args.get("alpha", 0.2))
        if not (0.0 < alpha < 1.0):
            raise ValueError("alpha must be strictly between 0 and 1")
        if preset == "lowpass":
            b = [alpha]
            a = [1.0, -(1.0 - alpha)]
        elif preset == "highpass":
            b = [alpha, -alpha]
            a = [1.0, -(1.0 - alpha)]
        else:
            raise ValueError("preset must be 'lowpass' or 'highpass'")
    else:
        b = _parse_floats(args.get("b"), "b", min_len=1)
        a = _parse_floats(args.get("a", [1.0]), "a", min_len=1)
        if abs(a[0]) < 1e-15:
            raise ValueError("a[0] must be non-zero")
        if a[0] != 1.0:
            a0 = a[0]
            b = [v / a0 for v in b]
            a = [v / a0 for v in a]

    n = len(sig)
    y = [0.0] * n
    for i in range(n):
        acc = 0.0
        for j, bj in enumerate(b):
            if i - j >= 0:
                acc += bj * sig[i - j]
        for k in range(1, len(a)):
            if i - k >= 0:
                acc -= a[k] * y[i - k]
        y[i] = acc

    return {
        "b": [round(v, 9) for v in b],
        "a": [round(v, 9) for v in a],
        "input_length": n,
        "output": [round(v, 9) for v in y],
        "stats": _signal_stats(y),
    }


def _tool_smooth_savgol(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_floats(args.get("signal"), "signal", min_len=3)
    window = args.get("window", 5)
    poly_order = args.get("poly_order", 2)
    if isinstance(window, bool) or not isinstance(window, int) or window < 3 or window % 2 == 0:
        raise ValueError("window must be an odd integer >= 3")
    if isinstance(poly_order, bool) or not isinstance(poly_order, int) or poly_order < 0 or poly_order >= window:
        raise ValueError("poly_order must be an integer with 0 <= poly_order < window")
    if window > len(sig):
        raise ValueError("window cannot exceed signal length")

    coeffs = _savgol_coeffs(window, poly_order)
    half = window // 2
    n = len(sig)
    out: list[float] = []
    for i in range(n):
        acc = 0.0
        for k, ck in enumerate(coeffs):
            idx = i + k - half
            if idx < 0:
                idx = -idx
            elif idx >= n:
                idx = 2 * (n - 1) - idx
            idx = max(0, min(n - 1, idx))
            acc += ck * sig[idx]
        out.append(acc)
    return {
        "window": window,
        "poly_order": poly_order,
        "coefficients": [round(c, 9) for c in coeffs],
        "output": [round(v, 9) for v in out],
        "stats": _signal_stats(out),
    }


def _tool_freq_response(args: dict[str, Any]) -> dict[str, Any]:
    b = _parse_floats(args.get("b"), "b", min_len=1)
    a = _parse_floats(args.get("a", [1.0]), "a", min_len=1)
    n_bins = args.get("n_bins", 17)
    if isinstance(n_bins, bool) or not isinstance(n_bins, int) or n_bins < 2:
        raise ValueError("n_bins must be an integer >= 2")

    freqs: list[float] = []
    mag: list[float] = []
    mag_db: list[float] = []
    phase_rad: list[float] = []
    for idx in range(n_bins):
        w = math.pi * idx / (n_bins - 1)
        num = sum(bk * cmath.exp(-1j * w * k) for k, bk in enumerate(b))
        den = sum(ak * cmath.exp(-1j * w * k) for k, ak in enumerate(a))
        h = num / den if abs(den) > 1e-15 else 0j
        m = abs(h)
        freqs.append(round(w / math.pi, 6))
        mag.append(round(m, 9))
        mag_db.append(round(20.0 * math.log10(max(m, 1e-12)), 6))
        phase_rad.append(round(cmath.phase(h), 9))

    return {
        "n_bins": n_bins,
        "normalized_freq_pi": freqs,
        "magnitude": mag,
        "magnitude_db": mag_db,
        "phase_rad": phase_rad,
    }


def _tool_resample_linear(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_floats(args.get("signal"), "signal", min_len=2)
    n = len(sig)
    if args.get("target_length") is not None:
        target = args["target_length"]
        if isinstance(target, bool) or not isinstance(target, int) or target < 2:
            raise ValueError("target_length must be an integer >= 2")
    elif args.get("src_rate") is not None and args.get("dst_rate") is not None:
        sr = float(args["src_rate"])
        dr = float(args["dst_rate"])
        if sr <= 0 or dr <= 0:
            raise ValueError("src_rate and dst_rate must be > 0")
        target = max(2, int(round(n * dr / sr)))
    else:
        raise ValueError("provide target_length or both src_rate and dst_rate")

    out: list[float] = []
    for i in range(target):
        pos = i * (n - 1) / (target - 1)
        lo = int(math.floor(pos))
        hi = min(n - 1, lo + 1)
        frac = pos - lo
        out.append(sig[lo] * (1.0 - frac) + sig[hi] * frac)

    return {
        "input_length": n,
        "output_length": target,
        "output": [round(v, 9) for v in out],
        "stats": _signal_stats(out),
    }


_DISPATCH = {
    "apply_fir": _tool_apply_fir,
    "apply_iir": _tool_apply_iir,
    "smooth_savgol": _tool_smooth_savgol,
    "freq_response": _tool_freq_response,
    "resample_linear": _tool_resample_linear,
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
    parser = argparse.ArgumentParser(prog="dsp_wave_filters")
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
