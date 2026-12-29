"""Pure-Python PCM WAV crossfade splicer with linear/equal-power curves and gap insertion."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-fade-splice"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "splice_wav_clips",
        "description": "Join multiple PCM WAV clips using linear or equal-power crossfades, or optional silence gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clip_paths": {"type": "array", "items": {"type": "string"}},
                "output_path": {"type": "string"},
                "crossfade_ms": {"type": "number", "default": 120.0},
                "gap_ms": {"type": "number", "default": 0.0},
                "curve": {"type": "string", "enum": ["equal_power", "linear"], "default": "equal_power"},
                "edge_fade_ms": {"type": "number", "default": 0.0},
            },
            "required": ["clip_paths", "output_path"],
        },
    },
    {
        "name": "check_clip_compatibility",
        "description": "Check whether multiple WAV clips share identical sample rate, channel count, and bit depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clip_paths": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["clip_paths"],
        },
    },
    {
        "name": "plan_splice_timeline",
        "description": "Compute cumulative start/end timestamps for spliced WAV clips without writing an output file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clip_paths": {"type": "array", "items": {"type": "string"}},
                "crossfade_ms": {"type": "number", "default": 120.0},
                "gap_ms": {"type": "number", "default": 0.0},
            },
            "required": ["clip_paths"],
        },
    },
    {
        "name": "generate_crossfade_curve",
        "description": "Generate normalized fade-out and fade-in gain curves for inspection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "curve": {"type": "string", "enum": ["equal_power", "linear"], "default": "equal_power"},
                "steps": {"type": "integer", "minimum": 2, "default": 9},
            },
        },
    },
]


def _fade_pair(t: float, curve: str) -> tuple[float, float]:
    clamped = max(0.0, min(1.0, t))
    if curve == "linear":
        return 1.0 - clamped, clamped
    if curve == "equal_power":
        angle = clamped * (math.pi * 0.5)
        return math.cos(angle), math.sin(angle)
    raise ValueError(f"Unsupported fade curve: {curve}")


def _read_wav_header(path: str) -> dict[str, Any]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
    return {
        "path": path,
        "sample_rate": sample_rate,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "sampwidth": sampwidth,
        "frames": nframes,
        "duration_sec": round(nframes / float(sample_rate), 4) if sample_rate else 0.0,
    }


def _read_wav_pcm(path: str) -> tuple[int, int, int, list[list[float]]]:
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


def _write_wav_pcm(path: str, sample_rate: int, channels: int, sampwidth: int, per_ch: list[list[float]]) -> None:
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


def _apply_edge_fades(per_ch: list[list[float]], fade_frames: int, curve: str) -> None:
    if fade_frames <= 0 or not per_ch:
        return
    n = len(per_ch[0])
    actual = min(fade_frames, n // 2)
    if actual <= 1:
        return
    for i in range(actual):
        t = i / float(actual - 1)
        g_out, g_in = _fade_pair(t, curve)
        for ch in per_ch:
            ch[i] *= g_in
            ch[n - actual + i] *= g_out


def generate_crossfade_curve(curve: str = "equal_power", steps: int = 9) -> dict[str, Any]:
    """Generate normalized fade-out and fade-in gain curves."""
    if curve not in {"equal_power", "linear"}:
        raise ValueError(f"Unsupported fade curve: {curve}")
    n = max(2, int(steps))
    points: list[dict[str, float]] = []
    for i in range(n):
        t = i / float(n - 1)
        g_out, g_in = _fade_pair(t, curve)
        power_sum = g_out * g_out + g_in * g_in
        points.append(
            {
                "t": round(t, 4),
                "fade_out": round(g_out, 4),
                "fade_in": round(g_in, 4),
                "power_sum": round(power_sum, 4),
            }
        )
    return {"curve": curve, "steps": n, "points": points}


def check_clip_compatibility(clip_paths: list[str]) -> dict[str, Any]:
    """Verify matching sample rate, channels, and bit depth across input WAV clips."""
    if not isinstance(clip_paths, list) or not clip_paths:
        raise ValueError("clip_paths must be a non-empty list.")
    headers = [_read_wav_header(p) for p in clip_paths]
    ref = headers[0]
    mismatches: list[dict[str, Any]] = []
    for idx, hdr in enumerate(headers[1:], start=2):
        diffs: list[str] = []
        if hdr["sample_rate"] != ref["sample_rate"]:
            diffs.append(f"sample_rate {hdr['sample_rate']} != {ref['sample_rate']}")
        if hdr["channels"] != ref["channels"]:
            diffs.append(f"channels {hdr['channels']} != {ref['channels']}")
        if hdr["bit_depth"] != ref["bit_depth"]:
            diffs.append(f"bit_depth {hdr['bit_depth']} != {ref['bit_depth']}")
        if diffs:
            mismatches.append({"clip_index": idx, "path": hdr["path"], "reasons": diffs})
    return {
        "clip_count": len(headers),
        "compatible": len(mismatches) == 0,
        "reference_format": {
            "sample_rate": ref["sample_rate"],
            "channels": ref["channels"],
            "bit_depth": ref["bit_depth"],
        },
        "mismatches": mismatches,
        "clips": [{k: v for k, v in h.items() if k != "sampwidth"} for h in headers],
    }


def plan_splice_timeline(
    clip_paths: list[str],
    crossfade_ms: float = 120.0,
    gap_ms: float = 0.0,
) -> dict[str, Any]:
    """Calculate cumulative start/end timestamps for spliced clips without writing audio."""
    compat = check_clip_compatibility(clip_paths)
    if not compat["compatible"]:
        raise ValueError(f"Incompatible WAV clip formats: {compat['mismatches']}")
    sr = compat["reference_format"]["sample_rate"]
    gap_frames = max(0, int(round(sr * max(0.0, float(gap_ms)) / 1000.0)))
    req_fade = 0 if gap_frames > 0 else max(0, int(round(sr * max(0.0, float(crossfade_ms)) / 1000.0)))

    timeline: list[dict[str, Any]] = []
    cursor = 0
    total_overlap = 0
    for idx, clip in enumerate(compat["clips"], start=1):
        nframes = clip["frames"]
        overlap = 0
        if idx > 1:
            if gap_frames > 0:
                cursor += gap_frames
            else:
                prev_len = timeline[-1]["frames"]
                overlap = min(req_fade, prev_len, nframes)
                cursor -= overlap
                total_overlap += overlap
        start_f = cursor
        end_f = start_f + nframes
        timeline.append(
            {
                "index": idx,
                "path": clip["path"],
                "frames": nframes,
                "overlap_in_frames": overlap,
                "start_sec": round(start_f / float(sr), 4),
                "end_sec": round(end_f / float(sr), 4),
                "duration_sec": round(nframes / float(sr), 4),
            }
        )
        cursor = end_f

    return {
        "clip_count": len(timeline),
        "sample_rate": sr,
        "total_frames": cursor,
        "total_duration_sec": round(cursor / float(sr), 4),
        "total_overlap_sec": round(total_overlap / float(sr), 4),
        "gap_ms": float(gap_ms),
        "timeline": timeline,
    }


def splice_wav_clips(
    clip_paths: list[str],
    output_path: str,
    crossfade_ms: float = 120.0,
    gap_ms: float = 0.0,
    curve: str = "equal_power",
    edge_fade_ms: float = 0.0,
) -> dict[str, Any]:
    """Splice multiple compatible PCM WAV files using crossfade or silence gap."""
    if curve not in {"equal_power", "linear"}:
        raise ValueError(f"Unsupported fade curve: {curve}")
    compat = check_clip_compatibility(clip_paths)
    if not compat["compatible"]:
        raise ValueError(f"Incompatible WAV clip formats: {compat['mismatches']}")

    sr, channels, sampwidth, acc = _read_wav_pcm(clip_paths[0])
    gap_frames = max(0, int(round(sr * max(0.0, float(gap_ms)) / 1000.0)))
    req_fade = 0 if gap_frames > 0 else max(0, int(round(sr * max(0.0, float(crossfade_ms)) / 1000.0)))
    timeline: list[dict[str, Any]] = [
        {
            "index": 1,
            "path": clip_paths[0],
            "start_sec": 0.0,
            "end_sec": round(len(acc[0]) / float(sr), 4),
            "overlap_in_ms": 0.0,
        }
    ]

    for idx, path in enumerate(clip_paths[1:], start=2):
        _, _, _, nxt = _read_wav_pcm(path)
        nxt_len = len(nxt[0])
        if gap_frames > 0:
            for ch in range(channels):
                acc[ch].extend([0.0] * gap_frames)
            start_f = len(acc[0])
            for ch in range(channels):
                acc[ch].extend(nxt[ch])
            overlap = 0
        else:
            acc_len = len(acc[0])
            overlap = min(req_fade, acc_len, nxt_len)
            start_f = acc_len - overlap
            if overlap > 0:
                denom = float(max(1, overlap - 1))
                for i in range(overlap):
                    g_out, g_in = _fade_pair(i / denom, curve)
                    pos = acc_len - overlap + i
                    for ch in range(channels):
                        acc[ch][pos] = acc[ch][pos] * g_out + nxt[ch][i] * g_in
            for ch in range(channels):
                acc[ch].extend(nxt[ch][overlap:])
        timeline.append(
            {
                "index": idx,
                "path": path,
                "start_sec": round(start_f / float(sr), 4),
                "end_sec": round(len(acc[0]) / float(sr), 4),
                "overlap_in_ms": round(overlap * 1000.0 / float(sr), 2),
            }
        )

    edge_frames = max(0, int(round(sr * max(0.0, float(edge_fade_ms)) / 1000.0)))
    _apply_edge_fades(acc, edge_frames, curve)
    _write_wav_pcm(output_path, sr, channels, sampwidth, acc)
    total_frames = len(acc[0]) if acc else 0
    return {
        "output_path": output_path,
        "sample_rate": sr,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "curve": curve,
        "clip_count": len(clip_paths),
        "total_frames": total_frames,
        "total_duration_sec": round(total_frames / float(sr), 4),
        "timeline": timeline,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "splice_wav_clips":
        return splice_wav_clips(**args)
    if name == "check_clip_compatibility":
        return check_clip_compatibility(**args)
    if name == "plan_splice_timeline":
        return plan_splice_timeline(**args)
    if name == "generate_crossfade_curve":
        return generate_crossfade_curve(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Crossfade & Multi-Join CLI")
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
