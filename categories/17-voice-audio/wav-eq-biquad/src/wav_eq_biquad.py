"""Pure-Python RBJ biquad peaking/shelf/pass EQ filter bank for PCM WAV audio."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-eq-biquad"

_VALID_TYPES = {"highpass", "lowpass", "lowshelf", "highshelf", "peaking"}

EQ_PRESETS: dict[str, dict[str, Any]] = {
    "podcast_voice": {
        "description": "Highpass rumble cut, gentle low-mid cleanup, and 3.5 kHz presence lift.",
        "bands": [
            {"type": "highpass", "freq_hz": 80.0, "q": 0.707, "gain_db": 0.0},
            {"type": "peaking", "freq_hz": 280.0, "q": 1.2, "gain_db": -2.5},
            {"type": "peaking", "freq_hz": 3500.0, "q": 1.1, "gain_db": 2.5},
            {"type": "highshelf", "freq_hz": 9000.0, "q": 0.707, "gain_db": 1.5},
        ],
    },
    "rumble_cut": {
        "description": "Clean 100 Hz highpass filter for wind and desk-bump removal.",
        "bands": [
            {"type": "highpass", "freq_hz": 100.0, "q": 0.707, "gain_db": 0.0},
        ],
    },
    "warm_broadcast": {
        "description": "Subtle low-shelf warmth and smooth high-frequency rolloff.",
        "bands": [
            {"type": "highpass", "freq_hz": 65.0, "q": 0.707, "gain_db": 0.0},
            {"type": "lowshelf", "freq_hz": 180.0, "q": 0.707, "gain_db": 2.5},
            {"type": "lowpass", "freq_hz": 12000.0, "q": 0.707, "gain_db": 0.0},
        ],
    },
    "clarity_presence": {
        "description": "Speech intelligibility boost around 2.5 kHz and gentle high shelf.",
        "bands": [
            {"type": "peaking", "freq_hz": 2500.0, "q": 1.0, "gain_db": 3.0},
            {"type": "highshelf", "freq_hz": 7500.0, "q": 0.707, "gain_db": 2.0},
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_biquad_eq_wav",
        "description": "Apply an RBJ biquad EQ chain (highpass, lowpass, lowshelf, highshelf, peaking) to a PCM WAV file with clip guard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "bands": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string", "enum": sorted(_VALID_TYPES)},
                            "freq_hz": {"type": "number"},
                            "q": {"type": "number", "default": 0.707},
                            "gain_db": {"type": "number", "default": 0.0},
                        },
                        "required": ["type", "freq_hz"],
                    },
                },
                "preset": {"type": "string"},
                "clip_guard": {"type": "boolean", "default": True},
                "headroom_db": {"type": "number", "default": -1.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "compute_eq_response",
        "description": "Compute combined magnitude (dB) and phase (deg) frequency response for biquad EQ bands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sample_rate": {"type": "integer", "minimum": 1000},
                "bands": {"type": "array", "items": {"type": "object"}},
                "frequencies_hz": {"type": "array", "items": {"type": "number"}},
                "points": {"type": "integer", "minimum": 4, "default": 16},
            },
            "required": ["sample_rate", "bands"],
        },
    },
    {
        "name": "list_eq_presets",
        "description": "List built-in speech and podcast RBJ biquad EQ presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "analyze_wav_band_energy",
        "description": "Measure peak/RMS dBFS, DC offset, and low/mid/high band energy ratios of a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
]


def _validate_band(band: dict[str, Any], sample_rate: int) -> dict[str, Any]:
    if not isinstance(band, dict):
        raise ValueError("Each EQ band must be an object.")
    ftype = str(band.get("type", "")).strip().lower()
    if ftype not in _VALID_TYPES:
        raise ValueError(f"Unsupported biquad filter type: {ftype}")
    freq = float(band.get("freq_hz", 0.0))
    nyquist = sample_rate * 0.5
    if freq <= 0.0 or freq >= nyquist:
        raise ValueError(f"freq_hz ({freq}) must be strictly between 0 and Nyquist ({nyquist}).")
    q = float(band.get("q", 0.707))
    if q <= 0.0:
        raise ValueError("q must be positive.")
    gain_db = float(band.get("gain_db", 0.0))
    if not (-24.0 <= gain_db <= 24.0):
        raise ValueError("gain_db must be between -24 and +24 dB.")
    return {"type": ftype, "freq_hz": freq, "q": q, "gain_db": gain_db}


def _design_rbj_biquad(band: dict[str, Any], sample_rate: int) -> tuple[float, float, float, float, float]:
    """Return normalized (b0, b1, b2, a1, a2) coefficients using RBJ Audio EQ Cookbook."""
    ftype = band["type"]
    freq = band["freq_hz"]
    q = band["q"]
    gain_db = band["gain_db"]

    w0 = 2.0 * math.pi * freq / float(sample_rate)
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)
    amp = 10.0 ** (gain_db / 40.0)

    if ftype == "lowpass":
        b0 = (1.0 - cos_w0) * 0.5
        b1 = 1.0 - cos_w0
        b2 = (1.0 - cos_w0) * 0.5
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif ftype == "highpass":
        b0 = (1.0 + cos_w0) * 0.5
        b1 = -(1.0 + cos_w0)
        b2 = (1.0 + cos_w0) * 0.5
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif ftype == "peaking":
        b0 = 1.0 + alpha * amp
        b1 = -2.0 * cos_w0
        b2 = 1.0 - alpha * amp
        a0 = 1.0 + alpha / amp
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha / amp
    elif ftype == "lowshelf":
        sqrt_a = math.sqrt(amp)
        two_sqrt_a_alpha = 2.0 * sqrt_a * alpha
        b0 = amp * ((amp + 1.0) - (amp - 1.0) * cos_w0 + two_sqrt_a_alpha)
        b1 = 2.0 * amp * ((amp - 1.0) - (amp + 1.0) * cos_w0)
        b2 = amp * ((amp + 1.0) - (amp - 1.0) * cos_w0 - two_sqrt_a_alpha)
        a0 = (amp + 1.0) + (amp - 1.0) * cos_w0 + two_sqrt_a_alpha
        a1 = -2.0 * ((amp - 1.0) + (amp + 1.0) * cos_w0)
        a2 = (amp + 1.0) + (amp - 1.0) * cos_w0 - two_sqrt_a_alpha
    else:  # highshelf
        sqrt_a = math.sqrt(amp)
        two_sqrt_a_alpha = 2.0 * sqrt_a * alpha
        b0 = amp * ((amp + 1.0) + (amp - 1.0) * cos_w0 + two_sqrt_a_alpha)
        b1 = -2.0 * amp * ((amp - 1.0) + (amp + 1.0) * cos_w0)
        b2 = amp * ((amp + 1.0) + (amp - 1.0) * cos_w0 - two_sqrt_a_alpha)
        a0 = (amp + 1.0) - (amp - 1.0) * cos_w0 + two_sqrt_a_alpha
        a1 = 2.0 * ((amp - 1.0) - (amp + 1.0) * cos_w0)
        a2 = (amp + 1.0) - (amp - 1.0) * cos_w0 - two_sqrt_a_alpha

    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _apply_biquad_channel(samples: list[float], coeffs: tuple[float, float, float, float, float]) -> list[float]:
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


def _read_wav_normalized(path: str) -> tuple[int, int, int, list[list[float]]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if sampwidth not in {1, 2}:
        raise ValueError(f"Only 8-bit and 16-bit PCM WAV are supported (got {sampwidth * 8}-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no audio channels.")

    per_channel: list[list[float]] = [[] for _ in range(channels)]
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            for ch in range(channels):
                per_channel[ch].append(ints[i + ch] / 32768.0)
    else:
        for i in range(0, len(raw), channels):
            for ch in range(channels):
                per_channel[ch].append((raw[i + ch] - 128) / 128.0)
    return sample_rate, channels, sampwidth, per_channel


def _write_wav_normalized(
    path: str,
    sample_rate: int,
    channels: int,
    sampwidth: int,
    per_channel: list[list[float]],
) -> None:
    nframes = len(per_channel[0]) if per_channel else 0
    with wave.open(path, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        if sampwidth == 2:
            packed_vals: list[int] = []
            for i in range(nframes):
                for ch in range(channels):
                    val = max(-1.0, min(1.0, per_channel[ch][i]))
                    iv = int(round(val * 32767.0))
                    packed_vals.append(max(-32768, min(32767, iv)))
            wf.writeframes(struct.pack(f"<{len(packed_vals)}h", *packed_vals))
        else:
            raw = bytearray()
            for i in range(nframes):
                for ch in range(channels):
                    val = max(-1.0, min(1.0, per_channel[ch][i]))
                    raw.append(max(0, min(255, int(round(val * 127.0 + 128.0)))))
            wf.writeframes(bytes(raw))


def _dbfs(linear: float) -> float:
    if linear <= 1e-12:
        return -120.0
    return round(20.0 * math.log10(linear), 2)


def _channel_stats(per_channel: list[list[float]]) -> tuple[float, float, float]:
    peak = 0.0
    sq_sum = 0.0
    dc_sum = 0.0
    count = 0
    for ch in per_channel:
        for s in ch:
            a = abs(s)
            if a > peak:
                peak = a
            sq_sum += s * s
            dc_sum += s
        count += len(ch)
    if count == 0:
        return 0.0, 0.0, 0.0
    return peak, math.sqrt(sq_sum / count), dc_sum / count


def list_eq_presets() -> dict[str, Any]:
    """Return built-in speech/podcast RBJ biquad EQ presets."""
    return {"preset_count": len(EQ_PRESETS), "presets": EQ_PRESETS}


def compute_eq_response(
    sample_rate: int,
    bands: list[dict[str, Any]],
    frequencies_hz: list[float] | None = None,
    points: int = 16,
) -> dict[str, Any]:
    """Compute magnitude (dB) and phase (degrees) response for a biquad band list."""
    if not isinstance(sample_rate, int) or sample_rate < 1000:
        raise ValueError("sample_rate must be an integer >= 1000.")
    if not isinstance(bands, list) or not bands:
        raise ValueError("bands must be a non-empty list.")
    validated = [_validate_band(b, sample_rate) for b in bands]
    coeffs_list = [_design_rbj_biquad(b, sample_rate) for b in validated]

    if frequencies_hz is not None:
        freqs = [float(f) for f in frequencies_hz]
    else:
        n_pts = max(4, int(points))
        f_min = 20.0
        f_max = min(20000.0, sample_rate * 0.48)
        log_min = math.log10(f_min)
        log_max = math.log10(f_max)
        freqs = [10.0 ** (log_min + (log_max - log_min) * i / (n_pts - 1)) for i in range(n_pts)]

    table: list[dict[str, float]] = []
    for f in freqs:
        if f <= 0.0 or f >= sample_rate * 0.5:
            raise ValueError(f"Frequency {f} Hz out of valid range (0, {sample_rate * 0.5}).")
        w = 2.0 * math.pi * f / float(sample_rate)
        z1 = cmath.exp(-1j * w)
        z2 = z1 * z1
        h_total = 1.0 + 0j
        for b0, b1, b2, a1, a2 in coeffs_list:
            num = b0 + b1 * z1 + b2 * z2
            den = 1.0 + a1 * z1 + a2 * z2
            h_total *= num / den
        mag = abs(h_total)
        mag_db = -120.0 if mag <= 1e-6 else round(20.0 * math.log10(mag), 3)
        phase_deg = round(math.degrees(cmath.phase(h_total)), 2)
        table.append({"freq_hz": round(f, 2), "magnitude_db": mag_db, "phase_deg": phase_deg})

    return {
        "sample_rate": sample_rate,
        "band_count": len(validated),
        "response": table,
    }


def apply_biquad_eq_wav(
    input_path: str,
    output_path: str,
    bands: list[dict[str, Any]] | None = None,
    preset: str | None = None,
    clip_guard: bool = True,
    headroom_db: float = -1.0,
) -> dict[str, Any]:
    """Process a PCM WAV file through an RBJ biquad EQ chain with optional clip guard."""
    if preset is not None:
        if preset not in EQ_PRESETS:
            raise ValueError(f"Unknown EQ preset: {preset}")
        active_bands = EQ_PRESETS[preset]["bands"]
    elif bands:
        active_bands = bands
    else:
        raise ValueError("Provide either bands or preset.")

    sample_rate, channels, sampwidth, per_channel = _read_wav_normalized(input_path)
    validated = [_validate_band(b, sample_rate) for b in active_bands]
    coeffs_list = [_design_rbj_biquad(b, sample_rate) for b in validated]

    in_peak, in_rms, _ = _channel_stats(per_channel)
    processed: list[list[float]] = []
    for ch in per_channel:
        buf = list(ch)
        for coeffs in coeffs_list:
            buf = _apply_biquad_channel(buf, coeffs)
        processed.append(buf)

    out_peak, _, _ = _channel_stats(processed)
    ceiling = 10.0 ** (float(headroom_db) / 20.0)
    trim_gain = 1.0
    clip_guard_engaged = False
    if clip_guard and out_peak > ceiling and out_peak > 0.0:
        trim_gain = ceiling / out_peak
        clip_guard_engaged = True
        processed = [[s * trim_gain for s in ch] for ch in processed]

    final_peak, final_rms, final_dc = _channel_stats(processed)
    _write_wav_normalized(output_path, sample_rate, channels, sampwidth, processed)

    return {
        "input_path": input_path,
        "output_path": output_path,
        "sample_rate": sample_rate,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "frames": len(per_channel[0]) if per_channel else 0,
        "band_count": len(validated),
        "input_peak_dbfs": _dbfs(in_peak),
        "input_rms_dbfs": _dbfs(in_rms),
        "output_peak_dbfs": _dbfs(final_peak),
        "output_rms_dbfs": _dbfs(final_rms),
        "output_dc_offset": round(final_dc, 6),
        "clip_guard_engaged": clip_guard_engaged,
        "trim_gain_db": round(20.0 * math.log10(trim_gain), 2) if trim_gain > 0 else 0.0,
    }


def analyze_wav_band_energy(input_path: str) -> dict[str, Any]:
    """Measure overall dBFS stats and relative low (<250 Hz), mid, and high (>4 kHz) energy."""
    sample_rate, channels, sampwidth, per_channel = _read_wav_normalized(input_path)
    peak, rms, dc = _channel_stats(per_channel)
    nframes = len(per_channel[0]) if per_channel else 0
    mono = [sum(per_channel[ch][i] for ch in range(channels)) / channels for i in range(nframes)]

    nyquist = sample_rate * 0.5
    low_cut = min(250.0, nyquist * 0.4)
    high_cut = min(4000.0, nyquist * 0.85)
    lp = _apply_biquad_channel(mono, _design_rbj_biquad({"type": "lowpass", "freq_hz": low_cut, "q": 0.707, "gain_db": 0.0}, sample_rate))
    hp = _apply_biquad_channel(mono, _design_rbj_biquad({"type": "highpass", "freq_hz": high_cut, "q": 0.707, "gain_db": 0.0}, sample_rate))
    mid = [mono[i] - lp[i] - hp[i] for i in range(nframes)]

    e_low = sum(s * s for s in lp)
    e_mid = sum(s * s for s in mid)
    e_high = sum(s * s for s in hp)
    e_tot = max(1e-12, e_low + e_mid + e_high)

    return {
        "input_path": input_path,
        "sample_rate": sample_rate,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "duration_sec": round(nframes / float(sample_rate), 4),
        "peak_dbfs": _dbfs(peak),
        "rms_dbfs": _dbfs(rms),
        "dc_offset": round(dc, 6),
        "band_energy_ratio": {
            "low": round(e_low / e_tot, 4),
            "mid": round(e_mid / e_tot, 4),
            "high": round(e_high / e_tot, 4),
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "apply_biquad_eq_wav":
        return apply_biquad_eq_wav(**args)
    if name == "compute_eq_response":
        return compute_eq_response(**args)
    if name == "list_eq_presets":
        return list_eq_presets()
    if name == "analyze_wav_band_energy":
        return analyze_wav_band_energy(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python RBJ Biquad EQ CLI")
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
