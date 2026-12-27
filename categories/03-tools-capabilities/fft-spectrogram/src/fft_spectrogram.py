"""Pure-Python STFT spectrogram builder and spectral-feature analyzer."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-fft-spectrogram"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_spectrogram",
        "description": "Compute STFT magnitude/dB spectrogram matrix with window and hop framing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "sample_rate": {"type": "number", "default": 1.0},
                "frame_size": {"type": "integer", "default": 32},
                "hop_size": {"type": "integer", "default": 16},
                "window": {"type": "string", "enum": ["hann", "hamming", "blackman", "boxcar"], "default": "hann"},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "spectral_features",
        "description": "Extract spectral centroid, bandwidth, rolloff, flatness, and RMS per frame.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "sample_rate": {"type": "number", "default": 1.0},
                "frame_size": {"type": "integer", "default": 32},
                "hop_size": {"type": "integer", "default": 16},
                "window": {"type": "string", "enum": ["hann", "hamming", "blackman", "boxcar"], "default": "hann"},
                "rolloff_pct": {"type": "number", "default": 0.85},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "track_peaks",
        "description": "Identify top-K dominant frequency peaks in each STFT frame.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signal": {"type": "array"},
                "sample_rate": {"type": "number", "default": 1.0},
                "frame_size": {"type": "integer", "default": 32},
                "hop_size": {"type": "integer", "default": 16},
                "top_k": {"type": "integer", "default": 3},
                "window": {"type": "string", "enum": ["hann", "hamming", "blackman", "boxcar"], "default": "hann"},
            },
            "required": ["signal"],
        },
    },
    {
        "name": "generate_chirp_or_tone",
        "description": "Synthesize a sine sum or linear chirp signal for STFT testing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sample_rate": {"type": "number", "default": 64.0},
                "duration": {"type": "number", "default": 1.0},
                "freqs": {"type": "array"},
                "chirp_start": {"type": "number"},
                "chirp_end": {"type": "number"},
            },
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_signal(raw: Any) -> list[float]:
    if not isinstance(raw, list) or len(raw) < 4:
        raise ValueError("signal must be a list of at least 4 numbers")
    out: list[float] = []
    for i, x in enumerate(raw):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError(f"signal[{i}] must be numeric")
        fv = float(x)
        if not math.isfinite(fv):
            raise ValueError(f"signal[{i}] must be finite")
        out.append(fv)
    return out


def _is_pow2(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def _fft(x: Sequence[complex]) -> list[complex]:
    n = len(x)
    if n <= 1:
        return list(x)
    even = _fft(x[0::2])
    odd = _fft(x[1::2])
    out = [0j] * n
    for k in range(n // 2):
        tw = cmath.exp(-2j * math.pi * k / n) * odd[k]
        out[k] = even[k] + tw
        out[k + n // 2] = even[k] - tw
    return out


def _window(name: str, size: int) -> list[float]:
    if size == 1:
        return [1.0]
    if name == "boxcar":
        return [1.0] * size
    if name == "hann":
        return [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (size - 1))) for i in range(size)]
    if name == "hamming":
        return [0.54 - 0.46 * math.cos(2.0 * math.pi * i / (size - 1)) for i in range(size)]
    if name == "blackman":
        return [
            0.42 - 0.5 * math.cos(2.0 * math.pi * i / (size - 1)) + 0.08 * math.cos(4.0 * math.pi * i / (size - 1))
            for i in range(size)
        ]
    raise ValueError("window must be 'hann', 'hamming', 'blackman', or 'boxcar'")


def _compute_stft(
    sig: Sequence[float], sample_rate: float, frame_size: int, hop_size: int, win_name: str
) -> tuple[list[float], list[float], list[list[float]], list[float]]:
    if sample_rate <= 0:
        raise ValueError("sample_rate must be > 0")
    if isinstance(frame_size, bool) or not isinstance(frame_size, int) or frame_size < 4 or not _is_pow2(frame_size):
        raise ValueError("frame_size must be a power-of-2 integer >= 4")
    if isinstance(hop_size, bool) or not isinstance(hop_size, int) or hop_size < 1:
        raise ValueError("hop_size must be a positive integer")

    win = _window(win_name, frame_size)
    win_norm = sum(win) or 1.0
    n_bins = frame_size // 2 + 1
    freqs = [k * sample_rate / frame_size for k in range(n_bins)]

    padded = list(sig)
    if len(padded) < frame_size:
        padded.extend([0.0] * (frame_size - len(padded)))

    times: list[float] = []
    mags: list[list[float]] = []
    rms_list: list[float] = []
    pos = 0
    while pos + frame_size <= len(padded):
        frame = padded[pos : pos + frame_size]
        rms_list.append(math.sqrt(sum(v * v for v in frame) / frame_size))
        windowed = [complex(frame[i] * win[i], 0.0) for i in range(frame_size)]
        spec = _fft(windowed)
        # Single-sided normalized magnitude
        row = []
        for k in range(n_bins):
            scale = 1.0 if (k == 0 or k == frame_size // 2) else 2.0
            row.append(abs(spec[k]) * scale / win_norm)
        mags.append(row)
        times.append((pos + 0.5 * frame_size) / sample_rate)
        pos += hop_size

    return times, freqs, mags, rms_list


def _tool_spectrogram(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_signal(args.get("signal"))
    sr = float(args.get("sample_rate", 1.0))
    fs = int(args.get("frame_size", 32))
    hop = int(args.get("hop_size", fs // 2))
    win = str(args.get("window", "hann"))
    times, freqs, mags, _ = _compute_stft(sig, sr, fs, hop, win)
    mag_db = [[round(20.0 * math.log10(max(v, 1e-12)), 4) for v in row] for row in mags]
    flat = [v for row in mags for v in row]
    return {
        "frame_count": len(times),
        "freq_bins": len(freqs),
        "frame_size": fs,
        "hop_size": hop,
        "window": win,
        "sample_rate": sr,
        "times": [round(t, 6) for t in times],
        "freqs_hz": [round(f, 6) for f in freqs],
        "magnitudes": [[round(v, 6) for v in row] for row in mags],
        "magnitude_db": mag_db,
        "stats": {
            "max_magnitude": round(max(flat), 6) if flat else 0.0,
            "mean_magnitude": round(sum(flat) / len(flat), 6) if flat else 0.0,
            "total_energy": round(sum(v * v for v in flat), 6),
        },
    }


def _tool_features(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_signal(args.get("signal"))
    sr = float(args.get("sample_rate", 1.0))
    fs = int(args.get("frame_size", 32))
    hop = int(args.get("hop_size", fs // 2))
    win = str(args.get("window", "hann"))
    rolloff_pct = float(args.get("rolloff_pct", 0.85))
    if not (0.0 < rolloff_pct <= 1.0):
        raise ValueError("rolloff_pct must be in (0, 1]")

    times, freqs, mags, rms_list = _compute_stft(sig, sr, fs, hop, win)
    frames: list[dict[str, Any]] = []
    for t, row, rms in zip(times, mags, rms_list):
        mag_sum = sum(row)
        powers = [v * v for v in row]
        pow_sum = sum(powers)
        if mag_sum > 1e-12:
            centroid = sum(f * v for f, v in zip(freqs, row)) / mag_sum
            bandwidth = math.sqrt(sum(((f - centroid) ** 2) * v for f, v in zip(freqs, row)) / mag_sum)
            geo = math.exp(sum(math.log(max(p, 1e-18)) for p in powers) / len(powers))
            arith = pow_sum / len(powers)
            flatness = geo / arith if arith > 1e-18 else 0.0
            threshold = rolloff_pct * pow_sum
            acc = 0.0
            rolloff = freqs[-1]
            for f, p in zip(freqs, powers):
                acc += p
                if acc >= threshold:
                    rolloff = f
                    break
        else:
            centroid = bandwidth = flatness = rolloff = 0.0
        frames.append(
            {
                "time": round(t, 6),
                "rms": round(rms, 6),
                "centroid_hz": round(centroid, 6),
                "bandwidth_hz": round(bandwidth, 6),
                "rolloff_hz": round(rolloff, 6),
                "flatness": round(flatness, 6),
            }
        )
    mean_centroid = sum(f["centroid_hz"] for f in frames) / len(frames) if frames else 0.0
    mean_flatness = sum(f["flatness"] for f in frames) / len(frames) if frames else 0.0
    return {
        "frame_count": len(frames),
        "mean_centroid_hz": round(mean_centroid, 6),
        "mean_flatness": round(mean_flatness, 6),
        "frames": frames,
    }


def _tool_track_peaks(args: dict[str, Any]) -> dict[str, Any]:
    sig = _parse_signal(args.get("signal"))
    sr = float(args.get("sample_rate", 1.0))
    fs = int(args.get("frame_size", 32))
    hop = int(args.get("hop_size", fs // 2))
    top_k = int(args.get("top_k", 3))
    win = str(args.get("window", "hann"))
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    times, freqs, mags, _ = _compute_stft(sig, sr, fs, hop, win)
    tracks: list[dict[str, Any]] = []
    dom_freqs: list[float] = []
    for t, row in zip(times, mags):
        order = sorted(range(len(row)), key=lambda i: -row[i])[: min(top_k, len(row))]
        peaks = [{"freq_hz": round(freqs[i], 6), "magnitude": round(row[i], 6)} for i in order]
        dom_freqs.append(peaks[0]["freq_hz"])
        tracks.append({"time": round(t, 6), "peaks": peaks})
    return {
        "frame_count": len(tracks),
        "dominant_freqs_hz": dom_freqs,
        "tracks": tracks,
    }


def _tool_generate(args: dict[str, Any]) -> dict[str, Any]:
    sr = float(args.get("sample_rate", 64.0))
    dur = float(args.get("duration", 1.0))
    if sr <= 0 or dur <= 0:
        raise ValueError("sample_rate and duration must be > 0")
    n = max(4, int(round(sr * dur)))
    if n > 8192:
        raise ValueError("sample count exceeds limit (8192)")
    if args.get("chirp_start") is not None and args.get("chirp_end") is not None:
        f0 = float(args["chirp_start"])
        f1 = float(args["chirp_end"])
        k = (f1 - f0) / dur
        sig = [math.sin(2.0 * math.pi * (f0 * (i / sr) + 0.5 * k * (i / sr) ** 2)) for i in range(n)]
        kind = "chirp"
    else:
        raw_freqs = args.get("freqs", [8.0])
        if not isinstance(raw_freqs, list) or not raw_freqs:
            raise ValueError("freqs must be a non-empty list of frequencies")
        freqs = [float(f) for f in raw_freqs]
        sig = [
            sum(math.sin(2.0 * math.pi * f * (i / sr)) for f in freqs) / len(freqs)
            for i in range(n)
        ]
        kind = "tone_sum"
    return {
        "kind": kind,
        "sample_rate": sr,
        "duration": dur,
        "length": n,
        "signal": [round(v, 8) for v in sig],
    }


_DISPATCH = {
    "compute_spectrogram": _tool_spectrogram,
    "spectral_features": _tool_features,
    "track_peaks": _tool_track_peaks,
    "generate_chirp_or_tone": _tool_generate,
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
    parser = argparse.ArgumentParser(prog="fft_spectrogram")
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
