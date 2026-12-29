"""Deterministic pure-Python white, Voss-McCartney pink, and Brownian noise WAV synthesizer."""

from __future__ import annotations

import argparse
import json
import math
import random
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-gen-noise"

_NOISE_COLORS = {"white", "pink", "brown"}

NOISE_PRESETS: dict[str, dict[str, Any]] = {
    "deep_focus": {
        "description": "Balanced warm pink-brown blend ideal for reading and coding.",
        "weights": {"white": 0.05, "pink": 0.55, "brown": 0.40},
        "target_peak_dbfs": -6.0,
    },
    "soft_rain": {
        "description": "Airy pink-forward masking noise with gentle white shimmer.",
        "weights": {"white": 0.25, "pink": 0.65, "brown": 0.10},
        "target_peak_dbfs": -8.0,
    },
    "warm_brown": {
        "description": "Deep low-end Brownian rumble for blocking conversation.",
        "weights": {"white": 0.0, "pink": 0.15, "brown": 0.85},
        "target_peak_dbfs": -5.0,
    },
    "studio_floor": {
        "description": "Subtle low-level pink noise bed for speech editing.",
        "weights": {"white": 0.10, "pink": 0.90, "brown": 0.0},
        "target_peak_dbfs": -24.0,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_noise_wav",
        "description": "Generate deterministic white, Voss-McCartney pink, or Brownian noise to a 16-bit PCM WAV file with fade envelopes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "color": {"type": "string", "enum": ["white", "pink", "brown"], "default": "pink"},
                "duration_sec": {"type": "number", "default": 5.0},
                "sample_rate": {"type": "integer", "default": 44100},
                "channels": {"type": "integer", "enum": [1, 2], "default": 1},
                "seed": {"type": "integer", "default": 42},
                "target_peak_dbfs": {"type": "number", "default": -6.0},
                "fade_in_ms": {"type": "number", "default": 150.0},
                "fade_out_ms": {"type": "number", "default": 150.0},
            },
            "required": ["output_path"],
        },
    },
    {
        "name": "mix_noise_layers_wav",
        "description": "Mix weighted white, pink, and brown noise layers into a single 16-bit PCM WAV soundscape.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "weights": {"type": "object"},
                "preset": {"type": "string"},
                "duration_sec": {"type": "number", "default": 5.0},
                "sample_rate": {"type": "integer", "default": 44100},
                "channels": {"type": "integer", "enum": [1, 2], "default": 1},
                "seed": {"type": "integer", "default": 42},
                "target_peak_dbfs": {"type": "number", "default": -6.0},
                "fade_in_ms": {"type": "number", "default": 150.0},
                "fade_out_ms": {"type": "number", "default": 150.0},
            },
            "required": ["output_path"],
        },
    },
    {
        "name": "measure_noise_tilt",
        "description": "Measure peak/RMS dBFS, lag-1 autocorrelation, and high-frequency difference ratio of a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "list_noise_presets",
        "description": "Return built-in white/pink/brown focus noise blend presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _gen_white(n: int, rng: random.Random) -> list[float]:
    return [rng.uniform(-1.0, 1.0) for _ in range(n)]


def _gen_pink_voss(n: int, rng: random.Random, num_rows: int = 12) -> list[float]:
    """Voss-McCartney algorithm generating approximate -3 dB/oct pink noise."""
    rows = [rng.uniform(-1.0, 1.0) for _ in range(num_rows)]
    running = sum(rows)
    out: list[float] = []
    mask = (1 << num_rows) - 1
    for i in range(n):
        c = i & mask
        if c != 0:
            tz = (c & -c).bit_length() - 1
            old_val = rows[tz]
            new_val = rng.uniform(-1.0, 1.0)
            rows[tz] = new_val
            running += new_val - old_val
        white = rng.uniform(-1.0, 1.0)
        out.append((running + white) / (num_rows + 1))
    return out


def _gen_brown(n: int, rng: random.Random, leak: float = 0.995) -> list[float]:
    """Leaky-integrated random walk generating approximate -6 dB/oct Brownian noise."""
    val = 0.0
    out: list[float] = []
    for _ in range(n):
        val = val * leak + rng.uniform(-1.0, 1.0) * 0.08
        out.append(val)
    return out


def _gen_color(color: str, n: int, rng: random.Random) -> list[float]:
    if color == "white":
        return _gen_white(n, rng)
    if color == "pink":
        return _gen_pink_voss(n, rng)
    if color == "brown":
        return _gen_brown(n, rng)
    raise ValueError(f"Unsupported noise color: {color}")


def _remove_dc(samples: list[float]) -> list[float]:
    if not samples:
        return samples
    mean = sum(samples) / len(samples)
    return [s - mean for s in samples]


def _normalize_and_fade(
    per_ch: list[list[float]],
    sample_rate: int,
    target_peak_dbfs: float,
    fade_in_ms: float,
    fade_out_ms: float,
) -> tuple[list[list[float]], float, float]:
    n = len(per_ch[0]) if per_ch else 0
    cleaned = [_remove_dc(ch) for ch in per_ch]
    raw_peak = max((abs(s) for ch in cleaned for s in ch), default=0.0)
    ceiling = 10.0 ** (min(0.0, float(target_peak_dbfs)) / 20.0)
    gain = (ceiling / raw_peak) if raw_peak > 1e-12 else 0.0
    scaled = [[s * gain for s in ch] for ch in cleaned]

    fi = min(n // 2, max(0, int(round(sample_rate * max(0.0, float(fade_in_ms)) / 1000.0))))
    fo = min(n // 2, max(0, int(round(sample_rate * max(0.0, float(fade_out_ms)) / 1000.0))))
    for ch in scaled:
        for i in range(fi):
            ch[i] *= i / float(max(1, fi - 1)) if fi > 1 else 0.0
        for i in range(fo):
            ch[n - fo + i] *= 1.0 - (i / float(max(1, fo - 1)) if fo > 1 else 1.0)

    final_peak = max((abs(s) for ch in scaled for s in ch), default=0.0)
    sq_sum = sum(s * s for ch in scaled for s in ch)
    count = sum(len(ch) for ch in scaled)
    final_rms = math.sqrt(sq_sum / count) if count else 0.0
    return scaled, final_peak, final_rms


def _write_wav16(path: str, sample_rate: int, channels: int, per_ch: list[list[float]]) -> None:
    n = len(per_ch[0]) if per_ch else 0
    vals: list[int] = []
    for i in range(n):
        for ch in range(channels):
            s = max(-1.0, min(1.0, per_ch[ch][i]))
            vals.append(max(-32768, min(32767, int(round(s * 32767.0)))))
    with wave.open(path, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def list_noise_presets() -> dict[str, Any]:
    """Return built-in white/pink/brown focus noise presets."""
    return {"preset_count": len(NOISE_PRESETS), "presets": NOISE_PRESETS}


def generate_noise_wav(
    output_path: str,
    color: str = "pink",
    duration_sec: float = 5.0,
    sample_rate: int = 44100,
    channels: int = 1,
    seed: int = 42,
    target_peak_dbfs: float = -6.0,
    fade_in_ms: float = 150.0,
    fade_out_ms: float = 150.0,
) -> dict[str, Any]:
    """Synthesize deterministic white, pink, or brown noise to a 16-bit PCM WAV file."""
    c_key = color.strip().lower()
    if c_key not in _NOISE_COLORS:
        raise ValueError(f"Unsupported noise color: {color}")
    dur = float(duration_sec)
    if dur <= 0.0 or dur > 600.0:
        raise ValueError("duration_sec must be in (0, 600].")
    sr = int(sample_rate)
    if sr < 4000 or sr > 192000:
        raise ValueError("sample_rate must be between 4000 and 192000 Hz.")
    ch_count = int(channels)
    if ch_count not in {1, 2}:
        raise ValueError("channels must be 1 or 2.")

    n = max(1, int(round(sr * dur)))
    per_ch = [_gen_color(c_key, n, random.Random(int(seed) + ch_idx * 7919)) for ch_idx in range(ch_count)]
    shaped, peak, rms = _normalize_and_fade(per_ch, sr, target_peak_dbfs, fade_in_ms, fade_out_ms)
    _write_wav16(output_path, sr, ch_count, shaped)
    return {
        "output_path": output_path,
        "color": c_key,
        "sample_rate": sr,
        "channels": ch_count,
        "bit_depth": 16,
        "seed": int(seed),
        "frames": n,
        "duration_sec": round(n / float(sr), 4),
        "peak_dbfs": _dbfs(peak),
        "rms_dbfs": _dbfs(rms),
    }


def mix_noise_layers_wav(
    output_path: str,
    weights: dict[str, float] | None = None,
    preset: str | None = None,
    duration_sec: float = 5.0,
    sample_rate: int = 44100,
    channels: int = 1,
    seed: int = 42,
    target_peak_dbfs: float = -6.0,
    fade_in_ms: float = 150.0,
    fade_out_ms: float = 150.0,
) -> dict[str, Any]:
    """Blend weighted white, pink, and brown noise layers into a single WAV file."""
    if preset is not None:
        if preset not in NOISE_PRESETS:
            raise ValueError(f"Unknown noise preset: {preset}")
        active_weights = dict(NOISE_PRESETS[preset]["weights"])
        if target_peak_dbfs == -6.0:
            target_peak_dbfs = float(NOISE_PRESETS[preset]["target_peak_dbfs"])
    elif weights:
        active_weights = {str(k).lower(): float(v) for k, v in weights.items() if float(v) > 0.0}
    else:
        raise ValueError("Provide either weights or preset.")

    if not active_weights:
        raise ValueError("At least one positive noise layer weight is required.")
    for k in active_weights:
        if k not in _NOISE_COLORS:
            raise ValueError(f"Unsupported noise color in weights: {k}")

    dur = float(duration_sec)
    if dur <= 0.0 or dur > 600.0:
        raise ValueError("duration_sec must be in (0, 600].")
    sr = int(sample_rate)
    ch_count = int(channels)
    if ch_count not in {1, 2}:
        raise ValueError("channels must be 1 or 2.")

    n = max(1, int(round(sr * dur)))
    w_sum = sum(active_weights.values())
    norm_weights = {k: v / w_sum for k, v in active_weights.items()}

    per_ch: list[list[float]] = []
    for ch_idx in range(ch_count):
        buf = [0.0] * n
        for layer_idx, (cname, w) in enumerate(sorted(norm_weights.items())):
            layer = _gen_color(cname, n, random.Random(int(seed) + ch_idx * 7919 + layer_idx * 1013))
            l_rms = math.sqrt(sum(s * s for s in layer) / n) or 1.0
            scale = w / l_rms
            for i in range(n):
                buf[i] += layer[i] * scale
        per_ch.append(buf)

    shaped, peak, rms = _normalize_and_fade(per_ch, sr, target_peak_dbfs, fade_in_ms, fade_out_ms)
    _write_wav16(output_path, sr, ch_count, shaped)
    return {
        "output_path": output_path,
        "weights": {k: round(v, 4) for k, v in norm_weights.items()},
        "sample_rate": sr,
        "channels": ch_count,
        "frames": n,
        "duration_sec": round(n / float(sr), 4),
        "peak_dbfs": _dbfs(peak),
        "rms_dbfs": _dbfs(rms),
    }


def measure_noise_tilt(input_path: str) -> dict[str, Any]:
    """Measure peak/RMS dBFS, lag-1 autocorrelation, and spectral tilt proxy of a WAV file."""
    with wave.open(input_path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth != 2:
        raise ValueError(f"Only 16-bit PCM WAV supported for tilt measurement (got {sampwidth * 8}-bit).")
    total = len(raw) // 2
    ints = struct.unpack(f"<{total}h", raw)
    mono = [sum(ints[i + ch] for ch in range(channels)) / (channels * 32768.0) for i in range(0, total, channels)]
    n = len(mono)
    if n < 2:
        raise ValueError("WAV file too short to measure tilt.")

    peak = max(abs(s) for s in mono)
    var = sum(s * s for s in mono) / n
    rms = math.sqrt(var)
    cov1 = sum(mono[i] * mono[i - 1] for i in range(1, n)) / (n - 1)
    lag1_corr = (cov1 / var) if var > 1e-12 else 0.0
    diff_var = sum((mono[i] - mono[i - 1]) ** 2 for i in range(1, n)) / (n - 1)
    hf_ratio = (diff_var / var) if var > 1e-12 else 0.0

    if lag1_corr > 0.82:
        est_color = "brown"
    elif lag1_corr > 0.25:
        est_color = "pink"
    else:
        est_color = "white"

    return {
        "input_path": input_path,
        "sample_rate": sample_rate,
        "channels": channels,
        "frames": n,
        "peak_dbfs": _dbfs(peak),
        "rms_dbfs": _dbfs(rms),
        "lag1_autocorr": round(lag1_corr, 4),
        "hf_diff_ratio": round(hf_ratio, 4),
        "estimated_color": est_color,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "generate_noise_wav":
        return generate_noise_wav(**args)
    if name == "mix_noise_layers_wav":
        return mix_noise_layers_wav(**args)
    if name == "measure_noise_tilt":
        return measure_noise_tilt(**args)
    if name == "list_noise_presets":
        return list_noise_presets()
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python White/Pink/Brown Noise WAV CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
