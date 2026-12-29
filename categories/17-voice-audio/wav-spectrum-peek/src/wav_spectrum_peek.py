"""Pure-Python Hann-windowed FFT/DFT Audio Spectrum & Pitch Lab."""

from __future__ import annotations

import argparse
import cmath
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-spectrum-peek"

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

FREQ_BANDS: tuple[tuple[str, float, float], ...] = (
    ("sub_bass", 20.0, 60.0),
    ("bass", 60.0, 250.0),
    ("low_mid", 250.0, 500.0),
    ("mid", 500.0, 2000.0),
    ("upper_mid", 2000.0, 4000.0),
    ("presence", 4000.0, 6000.0),
    ("air", 6000.0, 20000.0),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_wav_spectrum",
        "description": "Compute 7-band energy, spectral centroid/flatness/rolloff, and top frequency peaks for a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "fft_size": {"type": "integer", "default": 1024},
                "top_peaks": {"type": "integer", "default": 5},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "estimate_wav_pitch",
        "description": "Estimate dominant pitch via FFT peak and zero-crossing rate (ZCR) proxy with note mapping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "fft_size": {"type": "integer", "default": 2048},
                "min_hz": {"type": "number", "default": 50.0},
                "max_hz": {"type": "number", "default": 4000.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "render_ascii_spectrum",
        "description": "Render an ASCII horizontal bar chart of 7-band spectral energy for a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "fft_size": {"type": "integer", "default": 1024},
                "bar_width": {"type": "integer", "default": 32},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "compare_wav_spectra",
        "description": "Compare 7-band energy deltas, spectral centroid shift, and cosine similarity of two WAV files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference_path": {"type": "string"},
                "candidate_path": {"type": "string"},
                "fft_size": {"type": "integer", "default": 1024},
            },
            "required": ["reference_path", "candidate_path"],
        },
    },
]


def _read_wav_mono(path: str | Path) -> tuple[list[float], int]:
    wav_path = Path(path)
    if not wav_path.exists():
        raise FileNotFoundError(f"WAV file not found: {wav_path}")
    with wave.open(str(wav_path), "rb") as wf:
        ch = wf.getnchannels()
        width = wf.getsampwidth()
        sr = wf.getframerate()
        frames = wf.getnframes()
        if wf.getcomptype() != "NONE":
            raise ValueError(f"Only uncompressed PCM WAV supported, got {wf.getcomptype()}.")
        raw = wf.readframes(frames)

    if width == 1:
        interleaved = [(b - 128) / 128.0 for b in struct.unpack(f"<{len(raw)}B", raw)]
    elif width == 2:
        interleaved = [s / 32768.0 for s in struct.unpack(f"<{len(raw) // 2}h", raw)]
    elif width == 4:
        interleaved = [s / 2147483648.0 for s in struct.unpack(f"<{len(raw) // 4}i", raw)]
    else:
        raise ValueError(f"Unsupported sample width: {width}")
    if not interleaved:
        raise ValueError("WAV file contains no audio samples.")
    if ch == 1:
        return interleaved, sr
    mono = [sum(interleaved[i * ch + c] for c in range(ch)) / ch for i in range(len(interleaved) // ch)]
    return mono, sr


def _next_pow2(n: int) -> int:
    p = 64
    while p < n:
        p <<= 1
    return p


def _fft_radix2(values: list[complex]) -> list[complex]:
    n = len(values)
    if n <= 1:
        return values
    even = _fft_radix2(values[0::2])
    odd = _fft_radix2(values[1::2])
    combined = [0j] * n
    for k in range(n // 2):
        twiddle = cmath.exp(-2j * math.pi * k / n) * odd[k]
        combined[k] = even[k] + twiddle
        combined[k + n // 2] = even[k] - twiddle
    return combined


def _freq_to_note(freq_hz: float) -> dict[str, Any]:
    if freq_hz <= 0.0:
        return {"note": "N/A", "midi": None, "cents_off": 0.0}
    midi_float = 69.0 + 12.0 * math.log2(freq_hz / 440.0)
    midi = int(round(midi_float))
    cents = (midi_float - midi) * 100.0
    name = f"{NOTE_NAMES[midi % 12]}{(midi // 12) - 1}"
    return {"note": name, "midi": midi, "cents_off": round(cents, 1)}


def _compute_avg_magnitude(samples: list[float], fft_size: int) -> list[float]:
    n = _next_pow2(max(64, int(fft_size)))
    hop = n // 2
    window = [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (n - 1))) for i in range(n)]
    win_norm = sum(window) / 2.0
    half_bins = n // 2 + 1

    if len(samples) < n:
        padded = samples + [0.0] * (n - len(samples))
        frames = [padded]
    else:
        frames = [samples[pos : pos + n] for pos in range(0, len(samples) - n + 1, hop)]
        if len(frames) > 24:
            step = max(1, len(frames) // 24)
            frames = frames[::step][:24]

    accum = [0.0] * half_bins
    for frame in frames:
        windowed = [complex(frame[i] * window[i], 0.0) for i in range(n)]
        spec = _fft_radix2(windowed)
        for k in range(half_bins):
            accum[k] += abs(spec[k]) / max(1e-9, win_norm)
    return [val / len(frames) for val in accum]


def analyze_wav_spectrum(
    input_path: str | Path,
    fft_size: int = 1024,
    top_peaks: int = 5,
) -> dict[str, Any]:
    """Analyze WAV frequency spectrum, 7-band energies, centroid, rolloff, and peaks."""
    samples, sr = _read_wav_mono(input_path)
    n = _next_pow2(max(64, int(fft_size)))
    mags = _compute_avg_magnitude(samples, n)
    bin_hz = sr / n
    freqs = [k * bin_hz for k in range(len(mags))]
    powers = [m * m for m in mags]
    total_power = sum(powers)

    mag_sum = sum(mags)
    centroid = (sum(f * m for f, m in zip(freqs, mags)) / mag_sum) if mag_sum > 0.0 else 0.0

    # Spectral flatness (geometric mean / arithmetic mean of positive power bins)
    pos_powers = [max(1e-18, p) for p in powers[1:]]
    geom = math.exp(sum(math.log(p) for p in pos_powers) / len(pos_powers)) if pos_powers else 0.0
    arith = (sum(pos_powers) / len(pos_powers)) if pos_powers else 1.0
    flatness = min(1.0, geom / arith) if arith > 0.0 else 0.0

    # Spectral rolloff (frequency below which 85% of total energy resides)
    rolloff = 0.0
    if total_power > 0.0:
        cum = 0.0
        target = total_power * 0.85
        for f, p in zip(freqs, powers):
            cum += p
            if cum >= target:
                rolloff = f
                break

    bands: dict[str, dict[str, Any]] = {}
    for name, lo, hi in FREQ_BANDS:
        band_power = sum(p for f, p in zip(freqs, powers) if lo <= f < hi)
        share_pct = (band_power / total_power * 100.0) if total_power > 0.0 else 0.0
        band_db = 10.0 * math.log10(band_power) if band_power > 1e-18 else -120.0
        bands[name] = {
            "range_hz": f"{int(lo)}-{int(hi)}",
            "share_pct": round(share_pct, 2),
            "energy_db": round(band_db, 2),
        }

    peak_indices: list[int] = []
    for k in range(1, len(mags) - 1):
        if mags[k] >= mags[k - 1] and mags[k] >= mags[k + 1] and mags[k] > 1e-6:
            peak_indices.append(k)
    peak_indices.sort(key=lambda idx: mags[idx], reverse=True)
    peaks = [
        {
            "freq_hz": round(freqs[idx], 1),
            "magnitude": round(mags[idx], 5),
            **_freq_to_note(freqs[idx]),
        }
        for idx in peak_indices[: max(1, int(top_peaks))]
    ]

    return {
        "input_path": str(input_path),
        "sample_rate": sr,
        "fft_size": n,
        "bin_resolution_hz": round(bin_hz, 2),
        "spectral_centroid_hz": round(centroid, 1),
        "spectral_rolloff_hz": round(rolloff, 1),
        "spectral_flatness": round(flatness, 4),
        "bands": bands,
        "top_peaks": peaks,
    }


def estimate_wav_pitch(
    input_path: str | Path,
    fft_size: int = 2048,
    min_hz: float = 50.0,
    max_hz: float = 4000.0,
) -> dict[str, Any]:
    """Estimate pitch via FFT dominant peak and zero-crossing rate (ZCR) proxy."""
    samples, sr = _read_wav_mono(input_path)
    n = _next_pow2(max(128, int(fft_size)))
    mags = _compute_avg_magnitude(samples, n)
    bin_hz = sr / n

    best_k = 0
    best_mag = -1.0
    for k in range(1, len(mags) - 1):
        f = k * bin_hz
        if min_hz <= f <= max_hz and mags[k] > best_mag:
            best_mag = mags[k]
            best_k = k

    # Parabolic interpolation around peak bin for sub-bin accuracy
    fft_pitch = best_k * bin_hz
    if 0 < best_k < len(mags) - 1:
        y0, y1, y2 = mags[best_k - 1], mags[best_k], mags[best_k + 1]
        denom = (y0 - 2.0 * y1 + y2)
        if abs(denom) > 1e-12:
            delta = 0.5 * (y0 - y2) / denom
            fft_pitch = (best_k + max(-0.5, min(0.5, delta))) * bin_hz

    crossings = 0
    for i in range(1, len(samples)):
        if (samples[i - 1] < 0.0 <= samples[i]) or (samples[i - 1] >= 0.0 > samples[i]):
            crossings += 1
    duration_sec = len(samples) / sr
    zcr_per_sec = crossings / duration_sec if duration_sec > 0.0 else 0.0
    zcr_pitch = zcr_per_sec / 2.0

    return {
        "input_path": str(input_path),
        "sample_rate": sr,
        "fft_pitch_hz": round(fft_pitch, 2),
        "zcr_pitch_hz": round(zcr_pitch, 2),
        "zcr_per_sec": round(zcr_per_sec, 1),
        **_freq_to_note(fft_pitch),
    }


def render_ascii_spectrum(
    input_path: str | Path,
    fft_size: int = 1024,
    bar_width: int = 32,
) -> dict[str, Any]:
    """Render a compact ASCII bar chart across the 7 frequency bands."""
    analysis = analyze_wav_spectrum(input_path, fft_size=fft_size)
    max_pct = max((b["share_pct"] for b in analysis["bands"].values()), default=1.0)
    scale = max(1.0, max_pct)
    width = max(10, min(60, int(bar_width)))

    rows = [f"Spectrum ({analysis['sample_rate']} Hz, centroid={analysis['spectral_centroid_hz']} Hz):"]
    for name, info in analysis["bands"].items():
        filled = int(round(info["share_pct"] / scale * width))
        bar = "#" * filled + "." * (width - filled)
        rows.append(f"{name:<10s} [{bar}] {info['share_pct']:5.1f}% ({info['range_hz']} Hz)")
    return {
        "sample_rate": analysis["sample_rate"],
        "spectral_centroid_hz": analysis["spectral_centroid_hz"],
        "ascii_chart": "\n".join(rows),
    }


def compare_wav_spectra(
    reference_path: str | Path,
    candidate_path: str | Path,
    fft_size: int = 1024,
) -> dict[str, Any]:
    """Compare two WAV files across 7 bands, centroid shift, and cosine similarity."""
    ref = analyze_wav_spectrum(reference_path, fft_size=fft_size)
    cand = analyze_wav_spectrum(candidate_path, fft_size=fft_size)

    vec_r = [ref["bands"][b[0]]["share_pct"] for b in FREQ_BANDS]
    vec_c = [cand["bands"][b[0]]["share_pct"] for b in FREQ_BANDS]
    dot = sum(a * b for a, b in zip(vec_r, vec_c))
    norm_r = math.sqrt(sum(a * a for a in vec_r))
    norm_c = math.sqrt(sum(b * b for b in vec_c))
    cosine_sim = (dot / (norm_r * norm_c)) if (norm_r > 0.0 and norm_c > 0.0) else 0.0

    deltas = {
        b[0]: round(cand["bands"][b[0]]["share_pct"] - ref["bands"][b[0]]["share_pct"], 2)
        for b in FREQ_BANDS
    }
    return {
        "cosine_similarity": round(cosine_sim, 4),
        "centroid_delta_hz": round(cand["spectral_centroid_hz"] - ref["spectral_centroid_hz"], 1),
        "band_share_deltas_pct": deltas,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for wav-spectrum-peek."""
    args = arguments or {}
    if name == "analyze_wav_spectrum":
        return analyze_wav_spectrum(**args)
    if name == "estimate_wav_pitch":
        return estimate_wav_pitch(**args)
    if name == "render_ascii_spectrum":
        return render_ascii_spectrum(**args)
    if name == "compare_wav_spectra":
        return compare_wav_spectra(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python DFT Audio Spectrum & Pitch Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
