"""WAV Silence Trim — pure-Python PCM WAV loudness meter & silence processor.

Uses Python 3.12 stdlib only (`wave`, `struct`, `math`).
Supports 8-bit unsigned and 16/24/32-bit signed little-endian PCM WAV files.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-silence-trim"
DBFS_FLOOR = -120.0
SUPPORTED_WIDTHS = (1, 2, 3, 4)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_wav",
        "description": "Analyze a PCM WAV file for format metadata, RMS/peak dBFS loudness, crest factor, DC offset, clipping samples, and silence segments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string", "description": "Path to input PCM WAV file."},
                "threshold_db": {"type": "number", "description": "Silence threshold in dBFS (default -40.0)."},
                "min_silence_ms": {"type": "number", "description": "Minimum silence duration in ms (default 250)."},
                "window_ms": {"type": "number", "description": "Analysis window size in ms (default 20)."},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "plan_wav_trim",
        "description": "Build a non-destructive silence trim plan for a PCM WAV file (edges only or all internal silences).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "threshold_db": {"type": "number"},
                "min_silence_ms": {"type": "number"},
                "window_ms": {"type": "number"},
                "pad_ms": {"type": "number", "description": "Audio padding preserved around active segments (default 50)."},
                "mode": {"type": "string", "enum": ["edges", "all"], "description": "Trim leading/trailing edges or all silences."},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "process_wav",
        "description": "Apply silence trimming, optional peak normalization, and linear fade-in/out to a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "mode": {"type": "string", "enum": ["none", "edges", "all"]},
                "threshold_db": {"type": "number"},
                "min_silence_ms": {"type": "number"},
                "window_ms": {"type": "number"},
                "pad_ms": {"type": "number"},
                "target_peak_db": {"type": "number", "description": "Optional target peak dBFS (e.g. -1.0) for normalization."},
                "fade_in_ms": {"type": "number"},
                "fade_out_ms": {"type": "number"},
            },
            "required": ["input_path", "output_path"],
        },
    },
]


def _linear_to_dbfs(value: float) -> float:
    if value <= 0.0:
        return DBFS_FLOOR
    return round(max(DBFS_FLOOR, 20.0 * math.log10(value)), 3)


def _decode_pcm(raw: bytes, sampwidth: int) -> list[float]:
    if sampwidth == 1:
        return [(b - 128) / 128.0 for b in raw]
    if sampwidth == 2:
        count = len(raw) // 2
        return [s / 32768.0 for s in struct.unpack(f"<{count}h", raw[: count * 2])]
    if sampwidth == 3:
        samples: list[float] = []
        for idx in range(0, len(raw) - 2, 3):
            val = raw[idx] | (raw[idx + 1] << 8) | (raw[idx + 2] << 16)
            if val & 0x800000:
                val -= 0x1000000
            samples.append(val / 8388608.0)
        return samples
    if sampwidth == 4:
        count = len(raw) // 4
        return [s / 2147483648.0 for s in struct.unpack(f"<{count}i", raw[: count * 4])]
    raise ValueError(f"Unsupported sample width: {sampwidth} bytes")


def _encode_pcm(samples: list[float], sampwidth: int) -> bytes:
    if sampwidth == 1:
        out = bytearray(len(samples))
        for i, s in enumerate(samples):
            clamped = max(-1.0, min(1.0, s))
            out[i] = max(0, min(255, int(round(clamped * 127.0 + 128.0))))
        return bytes(out)
    if sampwidth == 2:
        ints = [max(-32768, min(32767, int(round(s * 32767.0)))) for s in samples]
        return struct.pack(f"<{len(ints)}h", *ints)
    if sampwidth == 3:
        out = bytearray()
        for s in samples:
            val = max(-8388608, min(8388607, int(round(s * 8388607.0))))
            if val < 0:
                val += 0x1000000
            out.extend((val & 0xFF, (val >> 8) & 0xFF, (val >> 16) & 0xFF))
        return bytes(out)
    if sampwidth == 4:
        ints = [max(-2147483648, min(2147483647, int(round(s * 2147483647.0)))) for s in samples]
        return struct.pack(f"<{len(ints)}i", *ints)
    raise ValueError(f"Unsupported sample width: {sampwidth} bytes")


def _read_wav(input_path: str) -> tuple[dict[str, Any], list[float]]:
    path = Path(str(input_path).strip())
    if not str(input_path).strip():
        raise ValueError("input_path must be a non-empty string")
    if not path.is_file():
        raise FileNotFoundError(f"WAV file not found: {path.name}")
    with wave.open(str(path), "rb") as wf:
        if wf.getcomptype() != "NONE":
            raise ValueError(f"Only uncompressed PCM WAV is supported (got {wf.getcomptype()})")
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        if channels <= 0 or framerate <= 0:
            raise ValueError("Invalid WAV header parameters")
        if sampwidth not in SUPPORTED_WIDTHS:
            raise ValueError(f"Unsupported PCM sample width: {sampwidth * 8}-bit")
        raw = wf.readframes(nframes)
    samples = _decode_pcm(raw, sampwidth)
    actual_frames = len(samples) // channels if channels else 0
    meta = {
        "channels": channels,
        "sample_width_bytes": sampwidth,
        "bit_depth": sampwidth * 8,
        "sample_rate": framerate,
        "frames": actual_frames,
        "duration_s": round(actual_frames / framerate, 4),
    }
    return meta, samples


def _detect_silences(
    samples: list[float],
    channels: int,
    sample_rate: int,
    threshold_db: float = -40.0,
    min_silence_ms: float = 250.0,
    window_ms: float = 20.0,
) -> list[dict[str, Any]]:
    total_frames = len(samples) // channels
    if total_frames == 0:
        return []
    win_frames = max(1, int(round(sample_rate * max(5.0, window_ms) / 1000.0)))
    thresh_lin = 10.0 ** (float(threshold_db) / 20.0)
    min_frames = max(1, int(round(sample_rate * max(0.0, min_silence_ms) / 1000.0)))

    silences: list[dict[str, Any]] = []
    run_start: int | None = None

    for start in range(0, total_frames, win_frames):
        end = min(total_frames, start + win_frames)
        s0 = start * channels
        s1 = end * channels
        seg = samples[s0:s1]
        rms = math.sqrt(sum(v * v for v in seg) / len(seg)) if seg else 0.0
        is_silent = rms < thresh_lin
        if is_silent and run_start is None:
            run_start = start
        elif not is_silent and run_start is not None:
            if start - run_start >= min_frames:
                silences.append({
                    "start_frame": run_start,
                    "end_frame": start,
                    "start_s": round(run_start / sample_rate, 4),
                    "end_s": round(start / sample_rate, 4),
                    "duration_s": round((start - run_start) / sample_rate, 4),
                })
            run_start = None

    if run_start is not None and total_frames - run_start >= min_frames:
        silences.append({
            "start_frame": run_start,
            "end_frame": total_frames,
            "start_s": round(run_start / sample_rate, 4),
            "end_s": round(total_frames / sample_rate, 4),
            "duration_s": round((total_frames - run_start) / sample_rate, 4),
        })
    return silences


def analyze_wav(
    input_path: str,
    threshold_db: float = -40.0,
    min_silence_ms: float = 250.0,
    window_ms: float = 20.0,
) -> dict[str, Any]:
    meta, samples = _read_wav(input_path)
    channels = meta["channels"]
    sr = meta["sample_rate"]
    if not samples:
        return {
            **meta,
            "peak_linear": 0.0,
            "peak_dbfs": DBFS_FLOOR,
            "rms_linear": 0.0,
            "rms_dbfs": DBFS_FLOOR,
            "crest_factor_db": 0.0,
            "dc_offset": 0.0,
            "clipping_samples": 0,
            "per_channel": [],
            "silence_segments": [],
            "silence_total_s": 0.0,
            "is_silent": True,
        }

    peak = max(abs(s) for s in samples)
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    dc = sum(samples) / len(samples)
    clip_count = sum(1 for s in samples if abs(s) >= 0.9999)
    peak_db = _linear_to_dbfs(peak)
    rms_db = _linear_to_dbfs(rms)
    crest_db = round(max(0.0, peak_db - rms_db), 3) if peak > 0 else 0.0

    per_channel: list[dict[str, Any]] = []
    for ch in range(channels):
        ch_samples = samples[ch::channels]
        ch_peak = max(abs(s) for s in ch_samples)
        ch_rms = math.sqrt(sum(s * s for s in ch_samples) / len(ch_samples))
        per_channel.append({
            "channel": ch,
            "peak_dbfs": _linear_to_dbfs(ch_peak),
            "rms_dbfs": _linear_to_dbfs(ch_rms),
            "dc_offset": round(sum(ch_samples) / len(ch_samples), 6),
        })

    silences = _detect_silences(samples, channels, sr, threshold_db, min_silence_ms, window_ms)
    silence_total = round(sum(seg["duration_s"] for seg in silences), 4)
    return {
        **meta,
        "peak_linear": round(peak, 6),
        "peak_dbfs": peak_db,
        "rms_linear": round(rms, 6),
        "rms_dbfs": rms_db,
        "crest_factor_db": crest_db,
        "dc_offset": round(dc, 6),
        "clipping_samples": clip_count,
        "threshold_db": float(threshold_db),
        "per_channel": per_channel,
        "silence_segments": silences,
        "silence_total_s": silence_total,
        "is_silent": peak == 0.0 or rms_db <= float(threshold_db),
    }


def _build_keep_ranges(
    total_frames: int,
    sample_rate: int,
    silences: list[dict[str, Any]],
    pad_ms: float,
    mode: str,
) -> list[tuple[int, int]]:
    if total_frames == 0 or mode == "none" or not silences:
        return [(0, total_frames)] if total_frames > 0 else []

    pad_frames = max(0, int(round(sample_rate * max(0.0, pad_ms) / 1000.0)))
    if mode == "edges":
        cut_list: list[dict[str, Any]] = []
        if silences[0]["start_frame"] == 0:
            cut_list.append(silences[0])
        if silences[-1]["end_frame"] == total_frames and silences[-1] is not silences[0]:
            cut_list.append(silences[-1])
        elif len(silences) == 1 and silences[0]["end_frame"] == total_frames and silences[0]["start_frame"] != 0:
            cut_list.append(silences[0])
    elif mode == "all":
        cut_list = silences
    else:
        raise ValueError(f"Invalid trim mode: {mode!r} (expected 'none', 'edges', or 'all')")

    keep: list[tuple[int, int]] = []
    cursor = 0
    for seg in cut_list:
        s = seg["start_frame"]
        e = seg["end_frame"]
        if s > cursor:
            k_start = max(0, cursor - (pad_frames if cursor > 0 else 0))
            k_end = min(total_frames, s + pad_frames)
            keep.append((k_start, k_end))
        cursor = e
    if cursor < total_frames:
        k_start = max(0, cursor - pad_frames)
        keep.append((k_start, total_frames))

    if not keep:
        return []
    merged: list[tuple[int, int]] = [keep[0]]
    for s, e in keep[1:]:
        prev_s, prev_e = merged[-1]
        if s <= prev_e:
            merged[-1] = (prev_s, max(prev_e, e))
        else:
            merged.append((s, e))
    return merged


def plan_wav_trim(
    input_path: str,
    threshold_db: float = -40.0,
    min_silence_ms: float = 250.0,
    window_ms: float = 20.0,
    pad_ms: float = 50.0,
    mode: str = "edges",
) -> dict[str, Any]:
    if mode not in ("edges", "all"):
        raise ValueError("mode must be 'edges' or 'all'")
    meta, samples = _read_wav(input_path)
    sr = meta["sample_rate"]
    total_frames = meta["frames"]
    silences = _detect_silences(samples, meta["channels"], sr, threshold_db, min_silence_ms, window_ms)
    keep_ranges = _build_keep_ranges(total_frames, sr, silences, pad_ms, mode)
    kept_frames = sum(e - s for s, e in keep_ranges)
    removed_frames = max(0, total_frames - kept_frames)
    pct_removed = round((removed_frames / total_frames) * 100.0, 2) if total_frames else 0.0
    return {
        **meta,
        "mode": mode,
        "threshold_db": float(threshold_db),
        "pad_ms": float(pad_ms),
        "keep_segments": [
            {
                "start_frame": s,
                "end_frame": e,
                "start_s": round(s / sr, 4),
                "end_s": round(e / sr, 4),
                "duration_s": round((e - s) / sr, 4),
            }
            for s, e in keep_ranges
        ],
        "trimmed_duration_s": round(kept_frames / sr, 4),
        "removed_duration_s": round(removed_frames / sr, 4),
        "percent_removed": pct_removed,
    }


def process_wav(
    input_path: str,
    output_path: str,
    mode: str = "edges",
    threshold_db: float = -40.0,
    min_silence_ms: float = 250.0,
    window_ms: float = 20.0,
    pad_ms: float = 50.0,
    target_peak_db: float | None = None,
    fade_in_ms: float = 0.0,
    fade_out_ms: float = 0.0,
) -> dict[str, Any]:
    if not str(output_path).strip():
        raise ValueError("output_path must be a non-empty string")
    if mode not in ("none", "edges", "all"):
        raise ValueError("mode must be 'none', 'edges', or 'all'")
    meta, samples = _read_wav(input_path)
    ch = meta["channels"]
    sr = meta["sample_rate"]
    sw = meta["sample_width_bytes"]

    silences = _detect_silences(samples, ch, sr, threshold_db, min_silence_ms, window_ms)
    keep_ranges = _build_keep_ranges(meta["frames"], sr, silences, pad_ms, mode)
    trimmed: list[float] = []
    for s, e in keep_ranges:
        trimmed.extend(samples[s * ch : e * ch])

    gain_db = 0.0
    if target_peak_db is not None and trimmed:
        cur_peak = max(abs(v) for v in trimmed)
        if cur_peak > 0.0:
            target_lin = 10.0 ** (min(0.0, float(target_peak_db)) / 20.0)
            gain = target_lin / cur_peak
            gain_db = round(20.0 * math.log10(gain), 3)
            trimmed = [max(-1.0, min(1.0, v * gain)) for v in trimmed]

    out_frames = len(trimmed) // ch if ch else 0
    if fade_in_ms > 0.0 and out_frames > 0:
        fi_frames = min(out_frames, int(round(sr * fade_in_ms / 1000.0)))
        for f in range(fi_frames):
            factor = f / fi_frames if fi_frames > 0 else 1.0
            base = f * ch
            for c in range(ch):
                trimmed[base + c] *= factor
    if fade_out_ms > 0.0 and out_frames > 0:
        fo_frames = min(out_frames, int(round(sr * fade_out_ms / 1000.0)))
        for i in range(fo_frames):
            factor = i / fo_frames if fo_frames > 0 else 1.0
            f = out_frames - 1 - i
            base = f * ch
            for c in range(ch):
                trimmed[base + c] *= factor

    out_path = Path(str(output_path).strip())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    encoded = _encode_pcm(trimmed, sw)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(ch)
        wf.setsampwidth(sw)
        wf.setframerate(sr)
        wf.writeframes(encoded)

    out_peak = max((abs(v) for v in trimmed), default=0.0)
    return {
        "output_path": out_path.name,
        "original_duration_s": meta["duration_s"],
        "output_duration_s": round(out_frames / sr, 4),
        "removed_duration_s": round(max(0.0, meta["duration_s"] - out_frames / sr), 4),
        "segments_kept": len(keep_ranges),
        "gain_applied_db": gain_db,
        "output_peak_dbfs": _linear_to_dbfs(out_peak),
        "fade_in_ms": float(fade_in_ms),
        "fade_out_ms": float(fade_out_ms),
        "bytes_written": len(encoded),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation safely."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "analyze_wav":
            res = analyze_wav(
                input_path=str(args.get("input_path", "")),
                threshold_db=float(args.get("threshold_db", -40.0)),
                min_silence_ms=float(args.get("min_silence_ms", 250.0)),
                window_ms=float(args.get("window_ms", 20.0)),
            )
            return {"ok": True, "result": res}
        if tool_name == "plan_wav_trim":
            res = plan_wav_trim(
                input_path=str(args.get("input_path", "")),
                threshold_db=float(args.get("threshold_db", -40.0)),
                min_silence_ms=float(args.get("min_silence_ms", 250.0)),
                window_ms=float(args.get("window_ms", 20.0)),
                pad_ms=float(args.get("pad_ms", 50.0)),
                mode=str(args.get("mode", "edges")),
            )
            return {"ok": True, "result": res}
        if tool_name == "process_wav":
            res = process_wav(
                input_path=str(args.get("input_path", "")),
                output_path=str(args.get("output_path", "")),
                mode=str(args.get("mode", "edges")),
                threshold_db=float(args.get("threshold_db", -40.0)),
                min_silence_ms=float(args.get("min_silence_ms", 250.0)),
                window_ms=float(args.get("window_ms", 20.0)),
                pad_ms=float(args.get("pad_ms", 50.0)),
                target_peak_db=float(args["target_peak_db"]) if args.get("target_peak_db") is not None else None,
                fade_in_ms=float(args.get("fade_in_ms", 0.0)),
                fade_out_ms=float(args.get("fade_out_ms", 0.0)),
            )
            return {"ok": True, "result": res}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, FileNotFoundError, TypeError, wave.Error, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WAV Silence Trim CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}))
        return 1
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
