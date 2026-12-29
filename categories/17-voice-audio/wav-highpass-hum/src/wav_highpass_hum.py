"""Pure-Python PCM WAV 50/60 Hz mains hum detector, RBJ biquad notch bank, and DC blocker."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-highpass-hum"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "remove_mains_hum_wav",
        "description": "Remove 50/60 Hz mains hum, harmonics, and sub-sonic DC offset from a PCM WAV file using RBJ biquad filters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "hum_hz": {"type": ["number", "string"], "default": "auto"},
                "harmonics": {"type": "integer", "default": 3},
                "notch_q": {"type": "number", "default": 25.0},
                "highpass_hz": {"type": "number", "default": 35.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "detect_mains_hum",
        "description": "Detect whether 50 Hz or 60 Hz electrical hum dominates a PCM WAV file via Goertzel DFT energy ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "harmonics": {"type": "integer", "default": 3},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "remove_dc_offset_wav",
        "description": "Measure and remove constant DC offset from each channel of a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "preview_notch_attenuation",
        "description": "Preview magnitude attenuation (dB) of an RBJ notch filter at and around hum_hz.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sample_rate": {"type": "integer", "default": 48000},
                "hum_hz": {"type": "number", "default": 60.0},
                "notch_q": {"type": "number", "default": 25.0},
            },
        },
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _design_notch(freq_hz: float, sample_rate: int, q: float) -> tuple[float, float, float, float, float]:
    w0 = 2.0 * math.pi * freq_hz / float(sample_rate)
    cos_w0 = math.cos(w0)
    alpha = math.sin(w0) / (2.0 * q)
    b0 = 1.0
    b1 = -2.0 * cos_w0
    b2 = 1.0
    a0 = 1.0 + alpha
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _design_highpass(freq_hz: float, sample_rate: int, q: float = 0.707) -> tuple[float, float, float, float, float]:
    w0 = 2.0 * math.pi * freq_hz / float(sample_rate)
    cos_w0 = math.cos(w0)
    alpha = math.sin(w0) / (2.0 * q)
    b0 = (1.0 + cos_w0) * 0.5
    b1 = -(1.0 + cos_w0)
    b2 = (1.0 + cos_w0) * 0.5
    a0 = 1.0 + alpha
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _apply_biquad(samples: list[float], coeffs: tuple[float, float, float, float, float]) -> list[float]:
    b0, b1, b2, a1, a2 = coeffs
    x1 = x2 = y1 = y2 = 0.0
    out: list[float] = []
    for x0 in samples:
        y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2 = x1
        x1 = x0
        y2 = y1
        y1 = y0
        out.append(y0)
    return out


def _read_wav(path: str) -> tuple[int, int, int, list[list[float]]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth not in {1, 2}:
        raise ValueError(f"Only 8-bit and 16-bit PCM WAV supported (got {sampwidth * 8}-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no audio channels.")
    per_ch: list[list[float]] = [[] for _ in range(channels)]
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            for ch in range(channels):
                per_ch[ch].append(ints[i + ch] / 32768.0)
    else:
        for i in range(0, len(raw), channels):
            for ch in range(channels):
                per_ch[ch].append((raw[i + ch] - 128) / 128.0)
    return sample_rate, channels, sampwidth, per_ch


def _write_wav(path: str, sample_rate: int, channels: int, sampwidth: int, per_ch: list[list[float]]) -> None:
    nframes = len(per_ch[0]) if per_ch else 0
    with wave.open(path, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        if sampwidth == 2:
            vals: list[int] = []
            for i in range(nframes):
                for ch in range(channels):
                    s = max(-1.0, min(1.0, per_ch[ch][i]))
                    vals.append(max(-32768, min(32767, int(round(s * 32767.0)))))
            wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))
        else:
            raw = bytearray()
            for i in range(nframes):
                for ch in range(channels):
                    s = max(-1.0, min(1.0, per_ch[ch][i]))
                    raw.append(max(0, min(255, int(round(s * 127.0 + 128.0)))))
            wf.writeframes(bytes(raw))


def _goertzel_amp(samples: list[float], sample_rate: int, freq_hz: float) -> float:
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


def _detect_from_mono(mono: list[float], sample_rate: int, harmonics: int) -> dict[str, Any]:
    n = len(mono)
    if n < 32:
        raise ValueError("WAV file too short for hum detection.")
    mean = sum(mono) / n
    centered = [s - mean for s in mono]
    denom = float(max(1, n - 1))
    windowed = [centered[i] * (0.5 - 0.5 * math.cos(2.0 * math.pi * i / denom)) for i in range(n)]
    rms = math.sqrt(sum(s * s for s in centered) / n)

    scores: dict[int, float] = {}
    bins: dict[str, float] = {}
    for base in (50, 60):
        sq_sum = 0.0
        for k in range(1, max(1, int(harmonics)) + 1):
            fk = float(base * k)
            if fk >= sample_rate * 0.49:
                break
            amp = _goertzel_amp(windowed, sample_rate, fk)
            sq_sum += amp * amp
            bins[f"{int(fk)}hz_dbfs"] = _dbfs(amp)
        scores[base] = math.sqrt(sq_sum)

    dom_hz = 50 if scores[50] >= scores[60] else 60
    dom_amp = scores[dom_hz]
    other_amp = scores[60 if dom_hz == 50 else 50]
    ratio = (dom_amp / max(1e-9, other_amp))
    hum_present = dom_amp > max(0.002, rms * 0.05) and ratio >= 1.35
    return {
        "dominant_hum_hz": dom_hz,
        "hum_detected": hum_present,
        "hum_50hz_dbfs": _dbfs(scores[50]),
        "hum_60hz_dbfs": _dbfs(scores[60]),
        "dc_offset": round(mean, 6),
        "rms_dbfs": _dbfs(rms),
        "harmonic_bins": bins,
    }


def detect_mains_hum(input_path: str, harmonics: int = 3) -> dict[str, Any]:
    """Detect dominant 50 Hz vs 60 Hz electrical hum energy in a WAV file."""
    sr, channels, _, per_ch = _read_wav(input_path)
    n = len(per_ch[0]) if per_ch else 0
    mono = [sum(per_ch[ch][i] for ch in range(channels)) / channels for i in range(n)]
    info = _detect_from_mono(mono, sr, harmonics)
    return {"input_path": input_path, "sample_rate": sr, "channels": channels, **info}


def remove_dc_offset_wav(input_path: str, output_path: str) -> dict[str, Any]:
    """Center each channel of a PCM WAV file around zero DC offset."""
    sr, channels, sampwidth, per_ch = _read_wav(input_path)
    before_dc: list[float] = []
    after_dc: list[float] = []
    cleaned: list[list[float]] = []
    for ch in per_ch:
        mean = sum(ch) / len(ch) if ch else 0.0
        before_dc.append(round(mean, 6))
        centered = [s - mean for s in ch]
        after_dc.append(round(sum(centered) / len(centered) if centered else 0.0, 6))
        cleaned.append(centered)
    _write_wav(output_path, sr, channels, sampwidth, cleaned)
    return {
        "input_path": input_path,
        "output_path": output_path,
        "sample_rate": sr,
        "channels": channels,
        "dc_before": before_dc,
        "dc_after": after_dc,
    }


def remove_mains_hum_wav(
    input_path: str,
    output_path: str,
    hum_hz: float | str = "auto",
    harmonics: int = 3,
    notch_q: float = 25.0,
    highpass_hz: float = 35.0,
) -> dict[str, Any]:
    """Remove 50/60 Hz mains hum, harmonics, and DC offset via RBJ biquad filters."""
    q_val = float(notch_q)
    if q_val <= 0.5:
        raise ValueError("notch_q must be > 0.5.")
    sr, channels, sampwidth, per_ch = _read_wav(input_path)
    n = len(per_ch[0]) if per_ch else 0
    mono_before = [sum(per_ch[ch][i] for ch in range(channels)) / channels for i in range(n)]
    det_before = _detect_from_mono(mono_before, sr, harmonics)

    if isinstance(hum_hz, str):
        if hum_hz.strip().lower() != "auto":
            raise ValueError(f"Invalid hum_hz value: {hum_hz}")
        target_hz = float(det_before["dominant_hum_hz"])
    else:
        target_hz = float(hum_hz)
        if target_hz <= 0.0 or target_hz >= sr * 0.49:
            raise ValueError("hum_hz must be strictly between 0 and Nyquist.")

    filter_chain: list[tuple[float, float, float, float, float]] = []
    if float(highpass_hz) > 0.0 and float(highpass_hz) < sr * 0.45:
        filter_chain.append(_design_highpass(float(highpass_hz), sr, q=0.707))
    notch_freqs: list[float] = []
    for k in range(1, max(1, int(harmonics)) + 1):
        fk = target_hz * k
        if fk >= sr * 0.49:
            break
        filter_chain.append(_design_notch(fk, sr, q_val))
        notch_freqs.append(round(fk, 2))

    processed: list[list[float]] = []
    for ch in per_ch:
        buf = list(ch)
        for coeffs in filter_chain:
            buf = _apply_biquad(buf, coeffs)
        processed.append(buf)

    _write_wav(output_path, sr, channels, sampwidth, processed)
    mono_after = [sum(processed[ch][i] for ch in range(channels)) / channels for i in range(n)]
    det_after = _detect_from_mono(mono_after, sr, harmonics)
    key = "hum_50hz_dbfs" if round(target_hz) == 50 else "hum_60hz_dbfs"
    attenuation = round(det_before[key] - det_after[key], 2)

    return {
        "input_path": input_path,
        "output_path": output_path,
        "sample_rate": sr,
        "channels": channels,
        "target_hum_hz": target_hz,
        "notch_freqs_hz": notch_freqs,
        "highpass_hz": float(highpass_hz),
        "hum_before_dbfs": det_before[key],
        "hum_after_dbfs": det_after[key],
        "hum_attenuation_db": attenuation,
        "dc_before": det_before["dc_offset"],
        "dc_after": det_after["dc_offset"],
    }


def preview_notch_attenuation(
    sample_rate: int = 48000,
    hum_hz: float = 60.0,
    notch_q: float = 25.0,
) -> dict[str, Any]:
    """Compute magnitude response (dB) around hum_hz for an RBJ notch filter."""
    sr = int(sample_rate)
    f0 = float(hum_hz)
    q = float(notch_q)
    if f0 <= 0.0 or f0 >= sr * 0.5:
        raise ValueError("hum_hz must be between 0 and Nyquist.")
    if q <= 0.5:
        raise ValueError("notch_q must be > 0.5.")
    b0, b1, b2, a1, a2 = _design_notch(f0, sr, q)
    offsets = (-20.0, -5.0, -2.0, -0.5, 0.0, 0.5, 2.0, 5.0, 20.0)
    points: list[dict[str, float]] = []
    for df in offsets:
        f = f0 + df
        if f <= 0.0 or f >= sr * 0.5:
            continue
        w = 2.0 * math.pi * f / float(sr)
        z1 = cmath.exp(-1j * w)
        z2 = z1 * z1
        h = (b0 + b1 * z1 + b2 * z2) / (1.0 + a1 * z1 + a2 * z2)
        mag = abs(h)
        db = -120.0 if mag <= 1e-6 else round(20.0 * math.log10(mag), 2)
        points.append({"freq_hz": round(f, 2), "magnitude_db": db})
    return {"sample_rate": sr, "hum_hz": f0, "notch_q": q, "points": points}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "remove_mains_hum_wav":
        return remove_mains_hum_wav(**args)
    if name == "detect_mains_hum":
        return detect_mains_hum(**args)
    if name == "remove_dc_offset_wav":
        return remove_dc_offset_wav(**args)
    if name == "preview_notch_attenuation":
        return preview_notch_attenuation(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Mains Hum & DC Notch CLI")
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
