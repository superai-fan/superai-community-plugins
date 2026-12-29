"""Pure-Python WAV Resample & Speed Lab using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-pitch-shift"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resample_wav",
        "description": "Convert a PCM WAV file to a target sample rate preserving duration (linear or cubic).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "target_rate": {"type": "integer", "minimum": 4000, "maximum": 96000},
                "method": {"type": "string", "enum": ["cubic", "linear"], "default": "cubic"},
                "max_peak_dbfs": {"type": "number", "default": -0.5},
            },
            "required": ["input_path", "output_path", "target_rate"],
        },
    },
    {
        "name": "change_wav_speed",
        "description": "Change WAV playback speed (varispeed resampling) keeping original sample rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "speed": {"type": "number", "minimum": 0.25, "maximum": 4.0},
                "method": {"type": "string", "enum": ["cubic", "linear"], "default": "cubic"},
                "max_peak_dbfs": {"type": "number", "default": -0.5},
            },
            "required": ["input_path", "output_path", "speed"],
        },
    },
    {
        "name": "shift_wav_semitones",
        "description": "Shift WAV pitch/speed by semitones using ratio = 2**(semitones/12).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "semitones": {"type": "number", "minimum": -24.0, "maximum": 24.0},
                "method": {"type": "string", "enum": ["cubic", "linear"], "default": "cubic"},
            },
            "required": ["input_path", "output_path", "semitones"],
        },
    },
    {
        "name": "preview_resample_stats",
        "description": "Preview output frame count, duration, pitch shift, and size ratio for a resample/speed transform.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_rate": {"type": "integer"},
                "source_frames": {"type": "integer"},
                "target_rate": {"type": "integer"},
                "speed": {"type": "number", "default": 1.0},
            },
            "required": ["source_rate", "source_frames"],
        },
    },
]


def _read_wav(path: str | Path) -> tuple[list[list[float]], int]:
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
        vals = [(b - 128) / 128.0 for b in struct.unpack(f"<{len(raw)}B", raw)]
    elif width == 2:
        vals = [s / 32768.0 for s in struct.unpack(f"<{len(raw) // 2}h", raw)]
    elif width == 4:
        vals = [s / 2147483648.0 for s in struct.unpack(f"<{len(raw) // 4}i", raw)]
    else:
        raise ValueError(f"Unsupported sample width: {width}")
    per_ch = [vals[c::ch] for c in range(ch)]
    if not per_ch or not per_ch[0]:
        raise ValueError("WAV file contains no audio samples.")
    return per_ch, sr


def _resample_channel(samples: list[float], out_len: int, method: str) -> list[float]:
    n = len(samples)
    if out_len <= 0:
        raise ValueError("Output frame count must be positive.")
    if n == 1:
        return [samples[0]] * out_len
    ratio = (n - 1) / max(1, out_len - 1) if out_len > 1 else 0.0
    out: list[float] = []
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        t = pos - idx
        if method == "linear":
            s0 = samples[min(idx, n - 1)]
            s1 = samples[min(idx + 1, n - 1)]
            out.append(s0 + (s1 - s0) * t)
        elif method == "cubic":
            p0 = samples[max(0, idx - 1)]
            p1 = samples[min(n - 1, idx)]
            p2 = samples[min(n - 1, idx + 1)]
            p3 = samples[min(n - 1, idx + 2)]
            t2 = t * t
            t3 = t2 * t
            val = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(val)
        else:
            raise ValueError(f"Unsupported interpolation method: {method}.")
    return out


def _limit_peak(channels: list[list[float]], max_peak_dbfs: float) -> tuple[list[list[float]], bool]:
    ceiling = min(0.9999, math.pow(10.0, max_peak_dbfs / 20.0))
    peak = max((abs(s) for ch in channels for s in ch), default=0.0)
    if peak <= ceiling or peak == 0.0:
        return channels, False
    scale = ceiling / peak
    return [[s * scale for s in ch] for ch in channels], True


def _write_wav(path: str | Path, channels: list[list[float]], sr: int) -> dict[str, Any]:
    n_ch = len(channels)
    n_frames = len(channels[0])
    interleaved: list[int] = []
    peak = 0.0
    for i in range(n_frames):
        for c in range(n_ch):
            s = max(-1.0, min(1.0, channels[c][i]))
            if abs(s) > peak:
                peak = abs(s)
            interleaved.append(int(round(s * 32767.0)))
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(n_ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))
    peak_db = round(20.0 * math.log10(peak), 2) if peak > 0 else -120.0
    return {
        "output_path": str(out_path),
        "sample_rate": sr,
        "channels": n_ch,
        "frames": n_frames,
        "duration_sec": round(n_frames / sr, 3),
        "peak_dbfs": peak_db,
    }


def resample_wav(
    input_path: str | Path,
    output_path: str | Path,
    target_rate: int,
    method: str = "cubic",
    max_peak_dbfs: float = -0.5,
) -> dict[str, Any]:
    """Convert WAV sample rate preserving duration using linear or cubic interpolation."""
    if not (4000 <= int(target_rate) <= 96000):
        raise ValueError("target_rate must be between 4000 and 96000 Hz.")
    channels, src_sr = _read_wav(input_path)
    src_frames = len(channels[0])
    out_frames = max(1, int(round(src_frames * int(target_rate) / src_sr)))
    resampled = [_resample_channel(ch, out_frames, method) for ch in channels]
    safe, scaled = _limit_peak(resampled, max_peak_dbfs=max_peak_dbfs)
    meta = _write_wav(output_path, safe, int(target_rate))
    meta["source_rate"] = src_sr
    meta["method"] = method
    meta["peak_scaled"] = scaled
    return meta


def change_wav_speed(
    input_path: str | Path,
    output_path: str | Path,
    speed: float,
    method: str = "cubic",
    max_peak_dbfs: float = -0.5,
) -> dict[str, Any]:
    """Apply varispeed playback scaling keeping original sample rate."""
    if not (0.25 <= float(speed) <= 4.0):
        raise ValueError("speed must be between 0.25 and 4.0.")
    channels, sr = _read_wav(input_path)
    src_frames = len(channels[0])
    out_frames = max(1, int(round(src_frames / float(speed))))
    resampled = [_resample_channel(ch, out_frames, method) for ch in channels]
    safe, scaled = _limit_peak(resampled, max_peak_dbfs=max_peak_dbfs)
    meta = _write_wav(output_path, safe, sr)
    meta["speed"] = float(speed)
    meta["semitone_shift"] = round(12.0 * math.log2(float(speed)), 2)
    meta["method"] = method
    meta["peak_scaled"] = scaled
    return meta


def shift_wav_semitones(
    input_path: str | Path,
    output_path: str | Path,
    semitones: float,
    method: str = "cubic",
) -> dict[str, Any]:
    """Shift pitch/tempo via varispeed resampling by semitones."""
    if not (-24.0 <= float(semitones) <= 24.0):
        raise ValueError("semitones must be between -24.0 and 24.0.")
    speed = math.pow(2.0, float(semitones) / 12.0)
    res = change_wav_speed(input_path, output_path, speed=speed, method=method)
    res["requested_semitones"] = float(semitones)
    return res


def preview_resample_stats(
    source_rate: int,
    source_frames: int,
    target_rate: int | None = None,
    speed: float = 1.0,
) -> dict[str, Any]:
    """Calculate projected frames, duration, size ratio, and pitch delta."""
    if source_rate <= 0 or source_frames <= 0 or speed <= 0.0:
        raise ValueError("source_rate, source_frames, and speed must be positive.")
    tgt_sr = int(target_rate) if target_rate is not None else int(source_rate)
    src_dur = source_frames / source_rate
    out_dur = src_dur / float(speed)
    out_frames = max(1, int(round(out_dur * tgt_sr)))
    return {
        "source_rate": int(source_rate),
        "target_rate": tgt_sr,
        "source_duration_sec": round(src_dur, 3),
        "output_duration_sec": round(out_frames / tgt_sr, 3),
        "source_frames": int(source_frames),
        "output_frames": out_frames,
        "size_ratio": round(out_frames / source_frames, 4),
        "semitone_shift": round(12.0 * math.log2(float(speed)), 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for wav-pitch-shift."""
    args = arguments or {}
    if name == "resample_wav":
        return resample_wav(**args)
    if name == "change_wav_speed":
        return change_wav_speed(**args)
    if name == "shift_wav_semitones":
        return shift_wav_semitones(**args)
    if name == "preview_resample_stats":
        return preview_resample_stats(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Resample & Speed Lab CLI")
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
