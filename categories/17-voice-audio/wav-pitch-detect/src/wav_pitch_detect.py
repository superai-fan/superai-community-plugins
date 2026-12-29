"""Pure-Python PCM WAV normalized autocorrelation F0 pitch tracker and note tuner."""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-pitch-detect"

_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_NOTE_OFFSETS = {
    "C": 0, "C#": 1, "DB": 1, "D": 2, "D#": 3, "EB": 3, "E": 4, "FB": 4,
    "F": 5, "E#": 5, "F#": 6, "GB": 6, "G": 7, "G#": 8, "AB": 8,
    "A": 9, "A#": 10, "BB": 10, "B": 11, "CB": 11,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "track_wav_pitch",
        "description": "Track windowed F0 pitch (Hz), nearest musical note, cents deviation, and voiced-frame ratio in a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "frame_ms": {"type": "number", "default": 40.0},
                "hop_ms": {"type": "number", "default": 20.0},
                "min_hz": {"type": "number", "default": 65.0},
                "max_hz": {"type": "number", "default": 1200.0},
                "voicing_threshold": {"type": "number", "default": 0.55},
                "a4_hz": {"type": "number", "default": 440.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "estimate_dominant_pitch",
        "description": "Estimate the dominant median fundamental pitch, musical note, and cents tuning error of a WAV clip.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "min_hz": {"type": "number", "default": 65.0},
                "max_hz": {"type": "number", "default": 1200.0},
                "a4_hz": {"type": "number", "default": 440.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "freq_to_musical_note",
        "description": "Map a frequency in Hz to nearest MIDI note number, note name, target Hz, and cents deviation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "freq_hz": {"type": "number"},
                "a4_hz": {"type": "number", "default": 440.0},
            },
            "required": ["freq_hz"],
        },
    },
    {
        "name": "note_to_freq_hz",
        "description": "Convert scientific pitch notation (e.g. A4, C#3, Bb5) to frequency in Hz.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "note": {"type": "string"},
                "a4_hz": {"type": "number", "default": 440.0},
            },
            "required": ["note"],
        },
    },
]


def freq_to_musical_note(freq_hz: float, a4_hz: float = 440.0) -> dict[str, Any]:
    """Map frequency (Hz) to nearest MIDI number, note name, and cents offset."""
    f = float(freq_hz)
    ref = float(a4_hz)
    if f <= 0.0:
        raise ValueError("freq_hz must be positive.")
    if ref <= 0.0:
        raise ValueError("a4_hz must be positive.")
    midi_float = 69.0 + 12.0 * math.log2(f / ref)
    midi = int(round(midi_float))
    cents = (midi_float - midi) * 100.0
    note_name = _NOTE_NAMES[midi % 12]
    octave = (midi // 12) - 1
    target_hz = ref * (2.0 ** ((midi - 69) / 12.0))
    return {
        "freq_hz": round(f, 2),
        "midi": midi,
        "note": f"{note_name}{octave}",
        "target_hz": round(target_hz, 2),
        "cents_offset": round(cents, 2),
        "in_tune": abs(cents) <= 10.0,
    }


def note_to_freq_hz(note: str, a4_hz: float = 440.0) -> dict[str, Any]:
    """Convert scientific pitch notation to Hz."""
    ref = float(a4_hz)
    if ref <= 0.0:
        raise ValueError("a4_hz must be positive.")
    m = re.match(r"^([A-Ga-g][#bB]?)(-?\d)$", str(note).strip())
    if not m:
        raise ValueError(f"Invalid musical note format: {note}")
    letter = m.group(1).upper()
    octave = int(m.group(2))
    if letter not in _NOTE_OFFSETS:
        raise ValueError(f"Unknown note letter: {letter}")
    midi = (octave + 1) * 12 + _NOTE_OFFSETS[letter]
    freq = ref * (2.0 ** ((midi - 69) / 12.0))
    canonical = f"{_NOTE_NAMES[midi % 12]}{(midi // 12) - 1}"
    return {
        "input_note": str(note).strip(),
        "canonical_note": canonical,
        "midi": midi,
        "freq_hz": round(freq, 3),
    }


def _read_wav_mono(path: str) -> tuple[int, list[float]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth not in {1, 2}:
        raise ValueError(f"Only 8-bit and 16-bit PCM WAV supported (got {sampwidth * 8}-bit).")
    if channels < 1:
        raise ValueError("WAV contains no channels.")
    mono: list[float] = []
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            mono.append(sum(ints[i + ch] for ch in range(channels)) / (channels * 32768.0))
    else:
        for i in range(0, len(raw), channels):
            mono.append(sum((raw[i + ch] - 128) for ch in range(channels)) / (channels * 128.0))
    return sample_rate, mono


def _frame_pitch_autocorr(
    frame: list[float],
    sample_rate: int,
    min_hz: float,
    max_hz: float,
    voicing_threshold: float,
) -> tuple[float, float]:
    n = len(frame)
    mean = sum(frame) / n
    centered = [s - mean for s in frame]
    energy = sum(s * s for s in centered)
    if energy <= 1e-6:
        return 0.0, 0.0

    min_lag = max(2, int(sample_rate / float(max_hz)))
    max_lag = min(n - 2, int(sample_rate / float(min_hz)))
    if min_lag >= max_lag:
        return 0.0, 0.0

    corrs: dict[int, float] = {}
    for lag in range(min_lag, max_lag + 1):
        limit = n - lag
        num = 0.0
        e1 = 0.0
        e2 = 0.0
        for i in range(limit):
            a = centered[i]
            b = centered[i + lag]
            num += a * b
            e1 += a * a
            e2 += b * b
        denom = math.sqrt(e1 * e2)
        corrs[lag] = (num / denom) if denom > 1e-12 else 0.0

    best_lag = max(corrs, key=lambda lg: corrs[lg])
    best_val = corrs[best_lag]
    if best_val < voicing_threshold:
        return 0.0, round(max(0.0, best_val), 4)

    # Prefer earliest local peak reaching >= 92% of global max to avoid sub-harmonic octave drops.
    early_threshold = max(voicing_threshold, best_val * 0.92)
    chosen_lag = best_lag
    for lag in range(min_lag + 1, best_lag):
        c = corrs[lag]
        if c >= early_threshold and c >= corrs[lag - 1] and c >= corrs[lag + 1]:
            chosen_lag = lag
            best_val = c
            break

    refined = float(chosen_lag)
    if (chosen_lag - 1) in corrs and (chosen_lag + 1) in corrs:
        y0 = corrs[chosen_lag - 1]
        y1 = corrs[chosen_lag]
        y2 = corrs[chosen_lag + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-9:
            shift = 0.5 * (y0 - y2) / denom
            if abs(shift) <= 1.0:
                refined += shift

    if refined <= 0.0:
        return 0.0, 0.0
    freq = sample_rate / refined
    return freq, round(min(1.0, max(0.0, best_val)), 4)


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def track_wav_pitch(
    input_path: str,
    frame_ms: float = 40.0,
    hop_ms: float = 20.0,
    min_hz: float = 65.0,
    max_hz: float = 1200.0,
    voicing_threshold: float = 0.55,
    a4_hz: float = 440.0,
) -> dict[str, Any]:
    """Track frame-by-frame F0 pitch, musical notes, cents, and voiced ratio."""
    if min_hz <= 0.0 or max_hz <= min_hz:
        raise ValueError("Require 0 < min_hz < max_hz.")
    sr, mono = _read_wav_mono(input_path)
    frame_len = max(64, int(round(sr * max(10.0, float(frame_ms)) / 1000.0)))
    hop_len = max(16, int(round(sr * max(5.0, float(hop_ms)) / 1000.0)))

    frames: list[dict[str, Any]] = []
    voiced_hz: list[float] = []
    pos = 0
    while pos + frame_len <= len(mono):
        chunk = mono[pos : pos + frame_len]
        f0, conf = _frame_pitch_autocorr(chunk, sr, min_hz, max_hz, voicing_threshold)
        t_sec = round(pos / float(sr), 4)
        if f0 > 0.0:
            note_info = freq_to_musical_note(f0, a4_hz=a4_hz)
            voiced_hz.append(f0)
            frames.append(
                {
                    "time_sec": t_sec,
                    "voiced": True,
                    "freq_hz": note_info["freq_hz"],
                    "note": note_info["note"],
                    "cents_offset": note_info["cents_offset"],
                    "confidence": conf,
                }
            )
        else:
            frames.append(
                {
                    "time_sec": t_sec,
                    "voiced": False,
                    "freq_hz": 0.0,
                    "note": "",
                    "cents_offset": 0.0,
                    "confidence": conf,
                }
            )
        pos += hop_len

    total = len(frames)
    voiced_count = len(voiced_hz)
    voiced_ratio = round(voiced_count / total, 4) if total else 0.0
    median_f0 = round(_median(voiced_hz), 2) if voiced_hz else 0.0
    return {
        "input_path": input_path,
        "sample_rate": sr,
        "frame_count": total,
        "voiced_frame_count": voiced_count,
        "voiced_ratio": voiced_ratio,
        "median_f0_hz": median_f0,
        "min_f0_hz": round(min(voiced_hz), 2) if voiced_hz else 0.0,
        "max_f0_hz": round(max(voiced_hz), 2) if voiced_hz else 0.0,
        "frames": frames,
    }


def estimate_dominant_pitch(
    input_path: str,
    min_hz: float = 65.0,
    max_hz: float = 1200.0,
    a4_hz: float = 440.0,
) -> dict[str, Any]:
    """Estimate dominant median pitch, musical note, and cents offset of a WAV clip."""
    tracked = track_wav_pitch(input_path, min_hz=min_hz, max_hz=max_hz, a4_hz=a4_hz)
    if tracked["voiced_frame_count"] == 0:
        return {
            "input_path": input_path,
            "voiced": False,
            "voiced_ratio": 0.0,
            "dominant_hz": 0.0,
            "note": "",
            "cents_offset": 0.0,
            "in_tune": False,
        }
    info = freq_to_musical_note(tracked["median_f0_hz"], a4_hz=a4_hz)
    return {
        "input_path": input_path,
        "voiced": True,
        "voiced_ratio": tracked["voiced_ratio"],
        "dominant_hz": info["freq_hz"],
        "midi": info["midi"],
        "note": info["note"],
        "target_hz": info["target_hz"],
        "cents_offset": info["cents_offset"],
        "in_tune": info["in_tune"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "track_wav_pitch":
        return track_wav_pitch(**args)
    if name == "estimate_dominant_pitch":
        return estimate_dominant_pitch(**args)
    if name == "freq_to_musical_note":
        return freq_to_musical_note(**args)
    if name == "note_to_freq_hz":
        return note_to_freq_hz(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python Autocorrelation Pitch Tracker CLI")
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
