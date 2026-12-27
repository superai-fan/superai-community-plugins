"""Pure-stdlib radix-2 FFT/DFT spectral analyzer, windowing, THD, and band-pass filter."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-fft-signal-kit"
_WINDOWS = ("rect", "hann", "hamming", "blackman")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_spectrum",
        "description": "Compute windowed radix-2 FFT one-sided magnitude, phase, and PSD bins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "number"}},
                "sample_rate": {"type": "number"},
                "window": {"type": "string", "enum": list(_WINDOWS)},
                "remove_dc": {"type": "boolean"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "find_dominant_freqs",
        "description": "Detect top-K dominant frequencies and energy shares from a sampled signal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "number"}},
                "sample_rate": {"type": "number"},
                "window": {"type": "string", "enum": list(_WINDOWS)},
                "top_k": {"type": "integer"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "harmonic_distortion",
        "description": "Compute harmonic magnitudes and Total Harmonic Distortion (THD) for a tone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "number"}},
                "sample_rate": {"type": "number"},
                "fundamental_hz": {"type": "number"},
                "max_harmonic": {"type": "integer"},
            },
            "required": ["samples", "sample_rate"],
        },
    },
    {
        "name": "bandpass_filter",
        "description": "Filter a 1D signal in the frequency domain (lowpass, highpass, bandpass).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "number"}},
                "sample_rate": {"type": "number"},
                "low_hz": {"type": "number"},
                "high_hz": {"type": "number"},
            },
            "required": ["samples", "sample_rate"],
        },
    },
    {
        "name": "apply_window",
        "description": "Apply rect, hann, hamming, or blackman window weights with coherent gain stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "number"}},
                "window": {"type": "string", "enum": list(_WINDOWS)},
            },
            "required": ["samples", "window"],
        },
    },
]


def _validate_samples(samples: Any, min_len: int = 2) -> list[float]:
    if not isinstance(samples, list) or len(samples) < min_len:
        raise ValueError(f"samples must be a list of at least {min_len} numbers")
    out: list[float] = []
    for x in samples:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
            raise ValueError(f"Invalid sample value: {x!r}")
        out.append(float(x))
    return out


def _window_coeffs(n: int, window: str) -> list[float]:
    if window not in _WINDOWS:
        raise ValueError(f"window must be one of {_WINDOWS}")
    if n <= 1 or window == "rect":
        return [1.0] * n
    denom = n - 1
    if window == "hann":
        return [0.5 * (1.0 - math.cos(2.0 * math.pi * i / denom)) for i in range(n)]
    if window == "hamming":
        return [0.54 - 0.46 * math.cos(2.0 * math.pi * i / denom) for i in range(n)]
    return [
        0.42 - 0.5 * math.cos(2.0 * math.pi * i / denom) + 0.08 * math.cos(4.0 * math.pi * i / denom)
        for i in range(n)
    ]


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def _fft(seq: list[complex], inverse: bool = False) -> list[complex]:
    """Iterative radix-2 Cooley-Tukey FFT."""
    n = len(seq)
    if n <= 1:
        return list(seq)
    buf = list(seq)
    # Bit-reversal permutation
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            buf[i], buf[j] = buf[j], buf[i]

    sign = 2.0 if inverse else -2.0
    length = 2
    while length <= n:
        half = length // 2
        w_step = cmath.exp(complex(0.0, sign * math.pi / length))
        for start in range(0, n, length):
            w = 1.0 + 0.0j
            for k in range(half):
                u = buf[start + k]
                v = buf[start + k + half] * w
                buf[start + k] = u + v
                buf[start + k + half] = u - v
                w *= w_step
        length <<= 1

    if inverse:
        return [x / n for x in buf]
    return buf


def apply_window(samples: list[float], window: str = "hann") -> dict[str, Any]:
    """Apply window function weights and report coherent gain / ENBW."""
    xs = _validate_samples(samples, min_len=1)
    w = _window_coeffs(len(xs), window)
    windowed = [round(a * b, 8) for a, b in zip(xs, w)]
    sum_w = sum(w)
    sum_w2 = sum(c * c for c in w)
    cg = sum_w / len(w) if w else 1.0
    enbw = (len(w) * sum_w2 / (sum_w * sum_w)) if sum_w > 0 else 1.0
    return {
        "window": window,
        "length": len(xs),
        "coherent_gain": round(cg, 6),
        "enbw_bins": round(enbw, 6),
        "weights": [round(c, 6) for c in w],
        "windowed": windowed,
    }


def compute_spectrum(
    samples: list[float],
    sample_rate: float = 1.0,
    window: str = "hann",
    remove_dc: bool = False,
) -> dict[str, Any]:
    """Compute windowed radix-2 FFT one-sided spectrum and PSD."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be > 0")
    xs = _validate_samples(samples, min_len=2)
    if remove_dc:
        mean = sum(xs) / len(xs)
        xs = [x - mean for x in xs]
    w = _window_coeffs(len(xs), window)
    cg = sum(w) / len(w) if sum(w) > 0 else 1.0
    n_fft = _next_pow2(len(xs))
    padded = [complex(xs[i] * w[i], 0.0) if i < len(xs) else 0j for i in range(n_fft)]
    spec = _fft(padded, inverse=False)

    half = n_fft // 2 + 1
    df = sample_rate / n_fft
    scale = 1.0 / (len(xs) * cg)
    bins: list[dict[str, Any]] = []
    for k in range(half):
        mag = abs(spec[k]) * scale * (1.0 if (k == 0 or k == n_fft // 2) else 2.0)
        psd = (abs(spec[k]) ** 2) / (sample_rate * sum(c * c for c in w))
        if 0 < k < n_fft // 2:
            psd *= 2.0
        bins.append({
            "bin": k,
            "freq_hz": round(k * df, 6),
            "magnitude": round(mag, 6),
            "phase_rad": round(cmath.phase(spec[k]), 6),
            "psd": round(psd, 8),
        })

    return {
        "input_length": len(xs),
        "fft_size": n_fft,
        "sample_rate": sample_rate,
        "freq_resolution_hz": round(df, 6),
        "window": window,
        "bins": bins,
    }


def find_dominant_freqs(
    samples: list[float],
    sample_rate: float = 1.0,
    window: str = "hann",
    top_k: int = 5,
) -> dict[str, Any]:
    """Extract top-K dominant frequency peaks and energy shares."""
    spec = compute_spectrum(samples, sample_rate=sample_rate, window=window, remove_dc=True)
    ac_bins = spec["bins"][1:]  # exclude DC
    total_power = sum(b["magnitude"] ** 2 for b in ac_bins)
    ranked = sorted(ac_bins, key=lambda b: -b["magnitude"])[: max(1, top_k)]
    peaks = [
        {
            "freq_hz": b["freq_hz"],
            "bin": b["bin"],
            "magnitude": b["magnitude"],
            "power_share": round((b["magnitude"] ** 2) / total_power, 4) if total_power > 0 else 0.0,
        }
        for b in ranked
    ]
    return {
        "sample_rate": sample_rate,
        "fft_size": spec["fft_size"],
        "peak_count": len(peaks),
        "fundamental_hz": peaks[0]["freq_hz"] if peaks else 0.0,
        "peaks": peaks,
    }


def harmonic_distortion(
    samples: list[float],
    sample_rate: float,
    fundamental_hz: float | None = None,
    max_harmonic: int = 5,
) -> dict[str, Any]:
    """Compute harmonic amplitudes and Total Harmonic Distortion (THD)."""
    spec = compute_spectrum(samples, sample_rate=sample_rate, window="hann", remove_dc=True)
    bins = spec["bins"]
    df = spec["freq_resolution_hz"]
    if fundamental_hz is None:
        best = max(bins[1:], key=lambda b: b["magnitude"])
        f0 = best["freq_hz"]
    else:
        f0 = float(fundamental_hz)
    if f0 <= 0:
        raise ValueError("fundamental_hz must be > 0")

    def mag_near(target_hz: float) -> float:
        idx = int(round(target_hz / df))
        if idx <= 0 or idx >= len(bins):
            return 0.0
        lo = max(1, idx - 1)
        hi = min(len(bins), idx + 2)
        return max(bins[k]["magnitude"] for k in range(lo, hi))

    v1 = mag_near(f0)
    harmonics: list[dict[str, Any]] = []
    sum_sq = 0.0
    for h in range(2, max(2, max_harmonic) + 1):
        hf = h * f0
        if hf >= sample_rate / 2.0:
            break
        vh = mag_near(hf)
        sum_sq += vh * vh
        harmonics.append({"harmonic": h, "freq_hz": round(hf, 4), "magnitude": round(vh, 6)})

    thd = (math.sqrt(sum_sq) / v1) if v1 > 0 else 0.0
    return {
        "fundamental_hz": round(f0, 4),
        "fundamental_magnitude": round(v1, 6),
        "thd_ratio": round(thd, 6),
        "thd_percent": round(thd * 100.0, 4),
        "harmonics": harmonics,
    }


def bandpass_filter(
    samples: list[float],
    sample_rate: float,
    low_hz: float | None = None,
    high_hz: float | None = None,
) -> dict[str, Any]:
    """Filter a real signal in the frequency domain using ideal spectral mask."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be > 0")
    if low_hz is None and high_hz is None:
        raise ValueError("Specify at least one of low_hz or high_hz")
    xs = _validate_samples(samples, min_len=2)
    n_orig = len(xs)
    n_fft = _next_pow2(n_orig)
    padded = [complex(xs[i], 0.0) if i < n_orig else 0j for i in range(n_fft)]
    spec = _fft(padded, inverse=False)

    df = sample_rate / n_fft
    kept_bins = 0
    for k in range(n_fft):
        freq = (k if k <= n_fft // 2 else (n_fft - k)) * df
        keep = True
        if low_hz is not None and freq < float(low_hz):
            keep = False
        if high_hz is not None and freq > float(high_hz):
            keep = False
        if keep:
            kept_bins += 1
        else:
            spec[k] = 0j

    filtered = [round(c.real, 6) for c in _fft(spec, inverse=True)[:n_orig]]
    raw_energy = sum(x * x for x in xs)
    flt_energy = sum(x * x for x in filtered)
    return {
        "input_length": n_orig,
        "fft_size": n_fft,
        "low_hz": low_hz,
        "high_hz": high_hz,
        "kept_bins": kept_bins,
        "energy_retained_ratio": round(flt_energy / raw_energy, 4) if raw_energy > 0 else 0.0,
        "filtered": filtered,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_spectrum":
            res = compute_spectrum(
                samples=args["samples"],
                sample_rate=float(args.get("sample_rate", 1.0)),
                window=str(args.get("window", "hann")),
                remove_dc=bool(args.get("remove_dc", False)),
            )
        elif tool_name == "find_dominant_freqs":
            res = find_dominant_freqs(
                samples=args["samples"],
                sample_rate=float(args.get("sample_rate", 1.0)),
                window=str(args.get("window", "hann")),
                top_k=int(args.get("top_k", 5)),
            )
        elif tool_name == "harmonic_distortion":
            res = harmonic_distortion(
                samples=args["samples"],
                sample_rate=float(args["sample_rate"]),
                fundamental_hz=args.get("fundamental_hz"),
                max_harmonic=int(args.get("max_harmonic", 5)),
            )
        elif tool_name == "bandpass_filter":
            res = bandpass_filter(
                samples=args["samples"],
                sample_rate=float(args["sample_rate"]),
                low_hz=args.get("low_hz"),
                high_hz=args.get("high_hz"),
            )
        elif tool_name == "apply_window":
            res = apply_window(samples=args["samples"], window=str(args["window"]))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="FFT spectral signal analyzer")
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
