"""Pure-Python PCM WAV RMS silence detector, segment manifest builder, and clip exporter."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-trim-silence"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_speech_segments",
        "description": "Detect non-destructive speech segment boundaries in a PCM WAV file using windowed RMS energy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "threshold_dbfs": {"type": "number", "default": -40.0},
                "window_ms": {"type": "number", "default": 20.0},
                "min_silence_ms": {"type": "number", "default": 350.0},
                "min_speech_ms": {"type": "number", "default": 200.0},
                "pad_ms": {"type": "number", "default": 80.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "detect_silence_intervals",
        "description": "List silence intervals and compute overall silence ratio of a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "threshold_dbfs": {"type": "number", "default": -40.0},
                "window_ms": {"type": "number", "default": 20.0},
                "min_silence_ms": {"type": "number", "default": 350.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "export_trimmed_segments",
        "description": "Export detected speech segments from a WAV file into numbered WAV clip files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_dir": {"type": "string"},
                "threshold_dbfs": {"type": "number", "default": -40.0},
                "min_silence_ms": {"type": "number", "default": 350.0},
                "min_speech_ms": {"type": "number", "default": 200.0},
                "pad_ms": {"type": "number", "default": 80.0},
                "prefix": {"type": "string", "default": "seg"},
            },
            "required": ["input_path", "output_dir"],
        },
    },
    {
        "name": "suggest_silence_threshold",
        "description": "Estimate ambient noise floor from low-energy windows and recommend an RMS silence threshold dBFS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "window_ms": {"type": "number", "default": 20.0},
                "margin_db": {"type": "number", "default": 10.0},
            },
            "required": ["input_path"],
        },
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _read_wav_mono_and_raw(path: str) -> tuple[int, int, int, int, bytes, list[float]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if sampwidth not in {1, 2, 3}:
        raise ValueError(f"Unsupported sample width: {sampwidth * 8}-bit (expected 8, 16, or 24-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no channels.")

    mono: list[float] = []
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            acc = 0.0
            for ch in range(channels):
                acc += ints[i + ch] / 32768.0
            mono.append(acc / channels)
    elif sampwidth == 1:
        for i in range(0, len(raw), channels):
            acc = 0.0
            for ch in range(channels):
                acc += (raw[i + ch] - 128) / 128.0
            mono.append(acc / channels)
    else:
        frame_bytes = 3 * channels
        frames = len(raw) // frame_bytes
        for f_idx in range(frames):
            base = f_idx * frame_bytes
            acc = 0.0
            for ch in range(channels):
                off = base + ch * 3
                val = raw[off] | (raw[off + 1] << 8) | (raw[off + 2] << 16)
                if val & 0x800000:
                    val -= 0x1000000
                acc += val / 8388608.0
            mono.append(acc / channels)
    return sample_rate, channels, sampwidth, nframes, raw, mono


def _window_rms_dbfs(mono: list[float], sample_rate: int, window_ms: float) -> tuple[int, list[float]]:
    win = max(1, int(round(sample_rate * max(1.0, float(window_ms)) / 1000.0)))
    levels: list[float] = []
    for start in range(0, len(mono), win):
        chunk = mono[start : start + win]
        if not chunk:
            continue
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk))
        levels.append(-120.0 if rms <= 1e-12 else 20.0 * math.log10(rms))
    return win, levels


def _merge_overlapping_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not spans:
        return []
    ordered = sorted(spans)
    merged: list[tuple[int, int]] = [ordered[0]]
    for s, e in ordered[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def _compute_segments_core(
    mono: list[float],
    sample_rate: int,
    threshold_dbfs: float,
    window_ms: float,
    min_silence_ms: float,
    min_speech_ms: float,
    pad_ms: float,
) -> list[dict[str, Any]]:
    total_frames = len(mono)
    if total_frames == 0:
        return []
    win, levels = _window_rms_dbfs(mono, sample_rate, window_ms)
    active = [lv >= float(threshold_dbfs) for lv in levels]

    raw_spans: list[tuple[int, int]] = []
    in_speech = False
    seg_start = 0
    for idx, is_on in enumerate(active):
        if is_on and not in_speech:
            in_speech = True
            seg_start = idx * win
        elif not is_on and in_speech:
            in_speech = False
            raw_spans.append((seg_start, min(total_frames, idx * win)))
    if in_speech:
        raw_spans.append((seg_start, total_frames))

    min_sil_frames = max(0, int(round(sample_rate * float(min_silence_ms) / 1000.0)))
    bridged: list[tuple[int, int]] = []
    for s, e in raw_spans:
        if bridged and (s - bridged[-1][1]) < min_sil_frames:
            bridged[-1] = (bridged[-1][0], e)
        else:
            bridged.append((s, e))

    min_sp_frames = max(1, int(round(sample_rate * float(min_speech_ms) / 1000.0)))
    pad_frames = max(0, int(round(sample_rate * float(pad_ms) / 1000.0)))
    kept = [(max(0, s - pad_frames), min(total_frames, e + pad_frames)) for s, e in bridged if (e - s) >= min_sp_frames]
    merged = _merge_overlapping_spans(kept)

    segments: list[dict[str, Any]] = []
    for idx, (sf, ef) in enumerate(merged, start=1):
        seg_samples = mono[sf:ef]
        rms = math.sqrt(sum(x * x for x in seg_samples) / len(seg_samples)) if seg_samples else 0.0
        peak = max((abs(x) for x in seg_samples), default=0.0)
        segments.append(
            {
                "index": idx,
                "start_frame": sf,
                "end_frame": ef,
                "start_sec": round(sf / float(sample_rate), 4),
                "end_sec": round(ef / float(sample_rate), 4),
                "duration_sec": round((ef - sf) / float(sample_rate), 4),
                "rms_dbfs": _dbfs(rms),
                "peak_dbfs": _dbfs(peak),
            }
        )
    return segments


def detect_speech_segments(
    input_path: str,
    threshold_dbfs: float = -40.0,
    window_ms: float = 20.0,
    min_silence_ms: float = 350.0,
    min_speech_ms: float = 200.0,
    pad_ms: float = 80.0,
) -> dict[str, Any]:
    """Detect non-destructive speech segment boundaries by RMS silence threshold."""
    sr, channels, sampwidth, nframes, _, mono = _read_wav_mono_and_raw(input_path)
    segments = _compute_segments_core(mono, sr, threshold_dbfs, window_ms, min_silence_ms, min_speech_ms, pad_ms)
    total_dur = round(nframes / float(sr), 4) if sr else 0.0
    speech_dur = round(sum(s["duration_sec"] for s in segments), 4)
    return {
        "input_path": input_path,
        "sample_rate": sr,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "total_duration_sec": total_dur,
        "speech_duration_sec": speech_dur,
        "silence_duration_sec": round(max(0.0, total_dur - speech_dur), 4),
        "segment_count": len(segments),
        "threshold_dbfs": float(threshold_dbfs),
        "segments": segments,
    }


def detect_silence_intervals(
    input_path: str,
    threshold_dbfs: float = -40.0,
    window_ms: float = 20.0,
    min_silence_ms: float = 350.0,
) -> dict[str, Any]:
    """Return silence spans and overall silence percentage of a WAV file."""
    sr, _, _, nframes, _, mono = _read_wav_mono_and_raw(input_path)
    win, levels = _window_rms_dbfs(mono, sr, window_ms)
    min_sil_frames = max(1, int(round(sr * float(min_silence_ms) / 1000.0)))

    intervals: list[dict[str, Any]] = []
    in_sil = False
    sil_start = 0
    for idx, lv in enumerate(levels):
        is_sil = lv < float(threshold_dbfs)
        if is_sil and not in_sil:
            in_sil = True
            sil_start = idx * win
        elif not is_sil and in_sil:
            in_sil = False
            sil_end = min(nframes, idx * win)
            if (sil_end - sil_start) >= min_sil_frames:
                intervals.append(
                    {
                        "start_sec": round(sil_start / float(sr), 4),
                        "end_sec": round(sil_end / float(sr), 4),
                        "duration_sec": round((sil_end - sil_start) / float(sr), 4),
                    }
                )
    if in_sil and (nframes - sil_start) >= min_sil_frames:
        intervals.append(
            {
                "start_sec": round(sil_start / float(sr), 4),
                "end_sec": round(nframes / float(sr), 4),
                "duration_sec": round((nframes - sil_start) / float(sr), 4),
            }
        )

    total_dur = round(nframes / float(sr), 4) if sr else 0.0
    sil_dur = round(sum(i["duration_sec"] for i in intervals), 4)
    ratio = round((sil_dur / total_dur) * 100.0, 2) if total_dur > 0 else 0.0
    return {
        "input_path": input_path,
        "total_duration_sec": total_dur,
        "silence_duration_sec": sil_dur,
        "silence_percent": ratio,
        "interval_count": len(intervals),
        "intervals": intervals,
    }


def export_trimmed_segments(
    input_path: str,
    output_dir: str,
    threshold_dbfs: float = -40.0,
    min_silence_ms: float = 350.0,
    min_speech_ms: float = 200.0,
    pad_ms: float = 80.0,
    prefix: str = "seg",
) -> dict[str, Any]:
    """Slice detected speech segments into individual WAV clip files."""
    sr, channels, sampwidth, nframes, raw, mono = _read_wav_mono_and_raw(input_path)
    segments = _compute_segments_core(mono, sr, threshold_dbfs, 20.0, min_silence_ms, min_speech_ms, pad_ms)
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    frame_bytes = channels * sampwidth
    safe_prefix = "".join(ch for ch in prefix if ch.isalnum() or ch in {"_", "-"}) or "seg"

    exported: list[dict[str, Any]] = []
    for seg in segments:
        sf = seg["start_frame"]
        ef = seg["end_frame"]
        clip_path = out_root / f"{safe_prefix}_{seg['index']:03d}.wav"
        with wave.open(str(clip_path), "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(sampwidth)
            wf.setframerate(sr)
            wf.writeframes(raw[sf * frame_bytes : ef * frame_bytes])
        exported.append({**seg, "output_path": str(clip_path)})

    return {
        "input_path": input_path,
        "output_dir": str(out_root),
        "total_frames": nframes,
        "exported_count": len(exported),
        "clips": exported,
    }


def suggest_silence_threshold(
    input_path: str,
    window_ms: float = 20.0,
    margin_db: float = 10.0,
) -> dict[str, Any]:
    """Estimate noise floor from the 15th-percentile RMS window and suggest a threshold."""
    sr, _, _, _, _, mono = _read_wav_mono_and_raw(input_path)
    _, levels = _window_rms_dbfs(mono, sr, window_ms)
    if not levels:
        raise ValueError("WAV file contains no audio samples.")
    ordered = sorted(levels)
    p15_idx = min(len(ordered) - 1, int(0.15 * len(ordered)))
    p90_idx = min(len(ordered) - 1, int(0.90 * len(ordered)))
    noise_floor = ordered[p15_idx]
    speech_level = ordered[p90_idx]
    suggested = min(speech_level - 6.0, noise_floor + float(margin_db))
    suggested = max(-70.0, min(-12.0, suggested))
    return {
        "input_path": input_path,
        "window_count": len(levels),
        "noise_floor_dbfs": round(noise_floor, 2),
        "speech_p90_dbfs": round(speech_level, 2),
        "dynamic_range_db": round(max(0.0, speech_level - noise_floor), 2),
        "suggested_threshold_dbfs": round(suggested, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "detect_speech_segments":
        return detect_speech_segments(**args)
    if name == "detect_silence_intervals":
        return detect_silence_intervals(**args)
    if name == "export_trimmed_segments":
        return export_trimmed_segments(**args)
    if name == "suggest_silence_threshold":
        return suggest_silence_threshold(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Auto-Split by Silence CLI")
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
