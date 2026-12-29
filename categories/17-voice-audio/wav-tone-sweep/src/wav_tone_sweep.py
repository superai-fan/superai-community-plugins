"""Pure-Python linear/log chirp, DTMF, stereo L/R ID WAV synthesizer and THD sanity meter."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-tone-sweep"

_DTMF_MAP: dict[str, tuple[float, float]] = {
    "1": (697.0, 1209.0), "2": (697.0, 1336.0), "3": (697.0, 1477.0), "A": (697.0, 1633.0),
    "4": (770.0, 1209.0), "5": (770.0, 1336.0), "6": (770.0, 1477.0), "B": (770.0, 1633.0),
    "7": (852.0, 1209.0), "8": (852.0, 1336.0), "9": (852.0, 1477.0), "C": (852.0, 1633.0),
    "*": (941.0, 1209.0), "0": (941.0, 1336.0), "#": (941.0, 1477.0), "D": (941.0, 1633.0),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_sweep_wav",
        "description": "Generate a phase-continuous linear or logarithmic sine frequency sweep (chirp) PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "start_hz": {"type": "number", "default": 100.0},
                "end_hz": {"type": "number", "default": 8000.0},
                "duration_sec": {"type": "number", "default": 2.0},
                "sample_rate": {"type": "integer", "default": 48000},
                "mode": {"type": "string", "enum": ["log", "linear"], "default": "log"},
                "peak_dbfs": {"type": "number", "default": -3.0},
                "fade_ms": {"type": "number", "default": 20.0},
            },
            "required": ["output_path"],
        },
    },
    {
        "name": "generate_dtmf_wav",
        "description": "Synthesize a DTMF dual-tone sequence (0-9, *, #, A-D) into a 16-bit PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "digits": {"type": "string"},
                "output_path": {"type": "string"},
                "tone_ms": {"type": "number", "default": 120.0},
                "gap_ms": {"type": "number", "default": 60.0},
                "sample_rate": {"type": "integer", "default": 16000},
                "peak_dbfs": {"type": "number", "default": -6.0},
            },
            "required": ["digits", "output_path"],
        },
    },
    {
        "name": "generate_stereo_id_wav",
        "description": "Generate a stereo L/R/center calibration burst WAV file for speaker channel verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "segment_ms": {"type": "number", "default": 400.0},
                "gap_ms": {"type": "number", "default": 150.0},
                "sample_rate": {"type": "integer", "default": 48000},
                "peak_dbfs": {"type": "number", "default": -6.0},
            },
            "required": ["output_path"],
        },
    },
    {
        "name": "measure_tone_thd",
        "description": "Estimate Total Harmonic Distortion (THD % and dB) of a single-tone WAV using pure DFT harmonic bins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "fundamental_hz": {"type": "number"},
                "harmonics": {"type": "integer", "default": 5},
            },
            "required": ["input_path", "fundamental_hz"],
        },
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _apply_edge_fade(samples: list[float], sample_rate: int, fade_ms: float) -> list[float]:
    n = len(samples)
    fade_n = min(n // 2, max(0, int(round(sample_rate * max(0.0, float(fade_ms)) / 1000.0))))
    if fade_n <= 1:
        return samples
    out = list(samples)
    denom = float(fade_n - 1)
    for i in range(fade_n):
        g = 0.5 * (1.0 - math.cos(math.pi * i / denom))
        out[i] *= g
        out[n - 1 - i] *= g
    return out


def _write_wav16(path: str, sample_rate: int, channels: int, interleaved: list[float]) -> None:
    vals = [max(-32768, min(32767, int(round(max(-1.0, min(1.0, s)) * 32767.0)))) for s in interleaved]
    with wave.open(path, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def generate_sweep_wav(
    output_path: str,
    start_hz: float = 100.0,
    end_hz: float = 8000.0,
    duration_sec: float = 2.0,
    sample_rate: int = 48000,
    mode: str = "log",
    peak_dbfs: float = -3.0,
    fade_ms: float = 20.0,
) -> dict[str, Any]:
    """Generate a linear or logarithmic sine frequency sweep WAV file."""
    if mode not in {"log", "linear"}:
        raise ValueError(f"Unsupported sweep mode: {mode}")
    f0 = float(start_hz)
    f1 = float(end_hz)
    dur = float(duration_sec)
    sr = int(sample_rate)
    if dur <= 0.0 or dur > 120.0:
        raise ValueError("duration_sec must be in (0, 120].")
    if f0 <= 0.0 or f1 <= 0.0 or max(f0, f1) >= sr * 0.5:
        raise ValueError(f"Frequencies must lie in (0, Nyquist={sr * 0.5}).")

    n = max(1, int(round(sr * dur)))
    amp = 10.0 ** (min(0.0, float(peak_dbfs)) / 20.0)
    phase = 0.0
    samples: list[float] = []
    ratio = f1 / f0
    denom = float(max(1, n - 1))
    for i in range(n):
        t = i / denom
        inst_freq = (f0 * (ratio ** t)) if mode == "log" else (f0 + (f1 - f0) * t)
        samples.append(amp * math.sin(phase))
        phase += 2.0 * math.pi * inst_freq / sr

    samples = _apply_edge_fade(samples, sr, fade_ms)
    _write_wav16(output_path, sr, 1, samples)
    peak = max((abs(s) for s in samples), default=0.0)
    return {
        "output_path": output_path,
        "mode": mode,
        "start_hz": f0,
        "end_hz": f1,
        "sample_rate": sr,
        "frames": n,
        "duration_sec": round(n / float(sr), 4),
        "peak_dbfs": _dbfs(peak),
    }


def generate_dtmf_wav(
    digits: str,
    output_path: str,
    tone_ms: float = 120.0,
    gap_ms: float = 60.0,
    sample_rate: int = 16000,
    peak_dbfs: float = -6.0,
) -> dict[str, Any]:
    """Encode a DTMF digit sequence into a 16-bit PCM WAV file."""
    seq = str(digits).strip().upper()
    if not seq:
        raise ValueError("digits must be a non-empty string.")
    for ch in seq:
        if ch not in _DTMF_MAP:
            raise ValueError(f"Unsupported DTMF character: {ch}")
    sr = int(sample_rate)
    tone_n = max(16, int(round(sr * max(10.0, float(tone_ms)) / 1000.0)))
    gap_n = max(0, int(round(sr * max(0.0, float(gap_ms)) / 1000.0)))
    amp = 0.5 * (10.0 ** (min(0.0, float(peak_dbfs)) / 20.0))

    out: list[float] = []
    for idx, ch in enumerate(seq):
        fl, fh = _DTMF_MAP[ch]
        burst = [
            amp * (math.sin(2.0 * math.pi * fl * i / sr) + math.sin(2.0 * math.pi * fh * i / sr))
            for i in range(tone_n)
        ]
        out.extend(_apply_edge_fade(burst, sr, 5.0))
        if idx + 1 < len(seq) and gap_n > 0:
            out.extend([0.0] * gap_n)

    _write_wav16(output_path, sr, 1, out)
    return {
        "output_path": output_path,
        "digits": seq,
        "digit_count": len(seq),
        "sample_rate": sr,
        "frames": len(out),
        "duration_sec": round(len(out) / float(sr), 4),
    }


def generate_stereo_id_wav(
    output_path: str,
    segment_ms: float = 400.0,
    gap_ms: float = 150.0,
    sample_rate: int = 48000,
    peak_dbfs: float = -6.0,
) -> dict[str, Any]:
    """Generate a stereo L (440 Hz), R (660 Hz), Center (550 Hz) calibration WAV."""
    sr = int(sample_rate)
    seg_n = max(64, int(round(sr * max(50.0, float(segment_ms)) / 1000.0)))
    gap_n = max(0, int(round(sr * max(0.0, float(gap_ms)) / 1000.0)))
    amp = 10.0 ** (min(0.0, float(peak_dbfs)) / 20.0)

    def burst(freq_hz: float) -> list[float]:
        raw = [amp * math.sin(2.0 * math.pi * freq_hz * i / sr) for i in range(seg_n)]
        return _apply_edge_fade(raw, sr, 15.0)

    interleaved: list[float] = []
    # Left only
    for s in burst(440.0):
        interleaved.extend((s, 0.0))
    interleaved.extend([0.0] * (gap_n * 2))
    # Right only
    for s in burst(660.0):
        interleaved.extend((0.0, s))
    interleaved.extend([0.0] * (gap_n * 2))
    # Center both
    for s in burst(550.0):
        interleaved.extend((s * 0.7071, s * 0.7071))

    _write_wav16(output_path, sr, 2, interleaved)
    frames = len(interleaved) // 2
    return {
        "output_path": output_path,
        "sample_rate": sr,
        "channels": 2,
        "frames": frames,
        "duration_sec": round(frames / float(sr), 4),
        "sequence": ["left_440hz", "right_660hz", "center_550hz"],
    }


def _goertzel_mag(samples: list[float], sample_rate: int, freq_hz: float) -> float:
    n = len(samples)
    if n == 0 or freq_hz <= 0.0 or freq_hz >= sample_rate * 0.5:
        return 0.0
    omega = 2.0 * math.pi * freq_hz / float(sample_rate)
    coeff = 2.0 * math.cos(omega)
    s_prev = s_prev2 = 0.0
    for x in samples:
        s = x + coeff * s_prev - s_prev2
        s_prev2 = s_prev
        s_prev = s
    power = s_prev2 * s_prev2 + s_prev * s_prev - coeff * s_prev * s_prev2
    return math.sqrt(max(0.0, power)) / (n * 0.5)


def measure_tone_thd(
    input_path: str,
    fundamental_hz: float,
    harmonics: int = 5,
) -> dict[str, Any]:
    """Estimate Total Harmonic Distortion (THD % and dB) at f0..k*f0."""
    f0 = float(fundamental_hz)
    if f0 <= 0.0:
        raise ValueError("fundamental_hz must be positive.")
    with wave.open(input_path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth != 2:
        raise ValueError(f"Only 16-bit PCM WAV supported (got {sampwidth * 8}-bit).")
    total = len(raw) // 2
    ints = struct.unpack(f"<{total}h", raw)
    mono = [sum(ints[i + ch] for ch in range(channels)) / (channels * 32768.0) for i in range(0, total, channels)]
    n = len(mono)
    if n < 16:
        raise ValueError("WAV file too short for THD measurement.")
    # Apply Hann window to suppress spectral leakage
    denom = float(max(1, n - 1))
    windowed = [mono[i] * (0.5 - 0.5 * math.cos(2.0 * math.pi * i / denom)) for i in range(n)]

    h1 = _goertzel_mag(windowed, sr, f0)
    harm_levels: dict[str, float] = {}
    harm_sq_sum = 0.0
    for k in range(2, max(2, int(harmonics)) + 1):
        fk = f0 * k
        if fk >= sr * 0.49:
            break
        mag = _goertzel_mag(windowed, sr, fk)
        harm_sq_sum += mag * mag
        rel_db = -120.0 if (h1 <= 1e-12 or mag <= 1e-12) else round(20.0 * math.log10(mag / h1), 2)
        harm_levels[f"h{k}_{int(round(fk))}hz_db"] = rel_db

    thd_ratio = (math.sqrt(harm_sq_sum) / h1) if h1 > 1e-12 else 0.0
    thd_pct = round(thd_ratio * 100.0, 4)
    thd_db = -120.0 if thd_ratio <= 1e-6 else round(20.0 * math.log10(thd_ratio), 2)
    return {
        "input_path": input_path,
        "sample_rate": sr,
        "fundamental_hz": f0,
        "fundamental_amp": round(h1, 5),
        "thd_percent": thd_pct,
        "thd_db": thd_db,
        "harmonics_rel_db": harm_levels,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "generate_sweep_wav":
        return generate_sweep_wav(**args)
    if name == "generate_dtmf_wav":
        return generate_dtmf_wav(**args)
    if name == "generate_stereo_id_wav":
        return generate_stereo_id_wav(**args)
    if name == "measure_tone_thd":
        return measure_tone_thd(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python Chirp, DTMF & Test-Tone WAV CLI")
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
