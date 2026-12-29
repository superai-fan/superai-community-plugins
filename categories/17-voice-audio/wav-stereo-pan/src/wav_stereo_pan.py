"""Pure-Python constant-power stereo panner and multi-track PCM WAV stem mixer."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-stereo-pan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pan_wav_stereo",
        "description": "Pan a mono or stereo PCM WAV file using the constant-power cos/sin pan law.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "pan": {"type": "number", "default": 0.0},
                "gain_db": {"type": "number", "default": 0.0},
                "soft_clip": {"type": "boolean", "default": True},
                "headroom_db": {"type": "number", "default": -1.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "mix_wav_stems",
        "description": "Mix multiple PCM WAV stems with per-track gain_db, pan, mute, and offset_ms into one stereo master WAV.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "pan": {"type": "number", "default": 0.0},
                            "gain_db": {"type": "number", "default": 0.0},
                            "offset_ms": {"type": "number", "default": 0.0},
                            "mute": {"type": "boolean", "default": False},
                        },
                        "required": ["path"],
                    },
                },
                "output_path": {"type": "string"},
                "soft_clip": {"type": "boolean", "default": True},
                "headroom_db": {"type": "number", "default": -1.0},
            },
            "required": ["tracks", "output_path"],
        },
    },
    {
        "name": "compute_pan_law_gains",
        "description": "Compute constant-power left/right linear gains, dB offsets, and power sum for a pan value in [-1, 1].",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pan": {"type": "number"},
            },
            "required": ["pan"],
        },
    },
    {
        "name": "measure_stereo_balance",
        "description": "Measure left/right RMS dBFS, balance delta, and mid/side energy ratio of a stereo WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def compute_pan_law_gains(pan: float) -> dict[str, Any]:
    """Return constant-power cos/sin stereo gains for pan in [-1.0, 1.0]."""
    p = float(pan)
    if p < -1.0 or p > 1.0:
        raise ValueError("pan must be in [-1.0, 1.0].")
    angle = (p + 1.0) * (math.pi * 0.25)
    g_left = math.cos(angle)
    g_right = math.sin(angle)
    return {
        "pan": round(p, 4),
        "left_gain": round(g_left, 4),
        "right_gain": round(g_right, 4),
        "left_db": _dbfs(g_left),
        "right_db": _dbfs(g_right),
        "power_sum": round(g_left * g_left + g_right * g_right, 4),
    }


def _read_wav_mono(path: str) -> tuple[int, int, list[float]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth not in {1, 2}:
        raise ValueError(f"Only 8-bit and 16-bit PCM WAV supported (got {sampwidth * 8}-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no audio channels.")
    mono: list[float] = []
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            mono.append(sum(ints[i + ch] for ch in range(channels)) / (channels * 32768.0))
    else:
        for i in range(0, len(raw), channels):
            mono.append(sum((raw[i + ch] - 128) for ch in range(channels)) / (channels * 128.0))
    return sample_rate, sampwidth, mono


def _write_stereo_wav16(path: str, sample_rate: int, left: list[float], right: list[float]) -> None:
    n = len(left)
    vals: list[int] = []
    for i in range(n):
        ls = max(-1.0, min(1.0, left[i]))
        rs = max(-1.0, min(1.0, right[i]))
        vals.append(max(-32768, min(32767, int(round(ls * 32767.0)))))
        vals.append(max(-32768, min(32767, int(round(rs * 32767.0)))))
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def _guard_headroom(
    left: list[float],
    right: list[float],
    soft_clip: bool,
    headroom_db: float,
) -> tuple[list[float], list[float], bool, float]:
    ceiling = 10.0 ** (float(headroom_db) / 20.0)
    peak = max((max(abs(s) for s in left) if left else 0.0), (max(abs(s) for s in right) if right else 0.0))
    if peak <= ceiling or peak <= 0.0:
        return left, right, False, 0.0
    if soft_clip:
        norm = math.tanh(1.0)
        soft_l = [math.tanh(s / ceiling) * (ceiling / norm) if abs(s) > ceiling * 0.7 else s for s in left]
        soft_r = [math.tanh(s / ceiling) * (ceiling / norm) if abs(s) > ceiling * 0.7 else s for s in right]
        peak2 = max((max(abs(s) for s in soft_l) if soft_l else 0.0), (max(abs(s) for s in soft_r) if soft_r else 0.0))
        if peak2 > ceiling and peak2 > 0.0:
            scale = ceiling / peak2
            return [s * scale for s in soft_l], [s * scale for s in soft_r], True, round(20.0 * math.log10(scale), 2)
        return soft_l, soft_r, True, 0.0
    scale = ceiling / peak
    return [s * scale for s in left], [s * scale for s in right], True, round(20.0 * math.log10(scale), 2)


def pan_wav_stereo(
    input_path: str,
    output_path: str,
    pan: float = 0.0,
    gain_db: float = 0.0,
    soft_clip: bool = True,
    headroom_db: float = -1.0,
) -> dict[str, Any]:
    """Pan a mono or stereo WAV file to stereo using the constant-power law."""
    gains = compute_pan_law_gains(pan)
    sr, _, mono = _read_wav_mono(input_path)
    lin_gain = 10.0 ** (float(gain_db) / 20.0)
    angle = (float(pan) + 1.0) * (math.pi * 0.25)
    gl = math.cos(angle) * lin_gain
    gr = math.sin(angle) * lin_gain
    left = [s * gl for s in mono]
    right = [s * gr for s in mono]
    left, right, engaged, trim_db = _guard_headroom(left, right, soft_clip, headroom_db)
    _write_stereo_wav16(output_path, sr, left, right)
    peak = max((max(abs(s) for s in left) if left else 0.0), (max(abs(s) for s in right) if right else 0.0))
    return {
        "input_path": input_path,
        "output_path": output_path,
        "sample_rate": sr,
        "channels": 2,
        "frames": len(left),
        "pan": gains["pan"],
        "left_gain": gains["left_gain"],
        "right_gain": gains["right_gain"],
        "output_peak_dbfs": _dbfs(peak),
        "headroom_guard_engaged": engaged,
        "trim_gain_db": trim_db,
    }


def mix_wav_stems(
    tracks: list[dict[str, Any]],
    output_path: str,
    soft_clip: bool = True,
    headroom_db: float = -1.0,
) -> dict[str, Any]:
    """Mix multiple WAV stems into a single constant-power stereo master WAV."""
    if not isinstance(tracks, list) or not tracks:
        raise ValueError("tracks must be a non-empty list.")
    active = [t for t in tracks if not bool(t.get("mute", False))]
    if not active:
        raise ValueError("All tracks are muted; nothing to mix.")

    loaded: list[dict[str, Any]] = []
    ref_sr: int | None = None
    max_len = 0
    for idx, tr in enumerate(active):
        path = str(tr.get("path", "")).strip()
        if not path:
            raise ValueError(f"tracks[{idx}] missing path.")
        pan = float(tr.get("pan", 0.0))
        compute_pan_law_gains(pan)
        gain_db = float(tr.get("gain_db", 0.0))
        offset_ms = max(0.0, float(tr.get("offset_ms", 0.0)))
        sr, _, mono = _read_wav_mono(path)
        if ref_sr is None:
            ref_sr = sr
        elif sr != ref_sr:
            raise ValueError(f"Sample rate mismatch: {path} is {sr} Hz (expected {ref_sr} Hz).")
        offset_f = int(round(sr * offset_ms / 1000.0))
        max_len = max(max_len, offset_f + len(mono))
        loaded.append({"mono": mono, "pan": pan, "gain_db": gain_db, "offset_f": offset_f, "path": path})

    assert ref_sr is not None
    mix_l = [0.0] * max_len
    mix_r = [0.0] * max_len
    for item in loaded:
        angle = (item["pan"] + 1.0) * (math.pi * 0.25)
        lin = 10.0 ** (item["gain_db"] / 20.0)
        gl = math.cos(angle) * lin
        gr = math.sin(angle) * lin
        off = item["offset_f"]
        mono = item["mono"]
        for i, s in enumerate(mono):
            mix_l[off + i] += s * gl
            mix_r[off + i] += s * gr

    mix_l, mix_r, engaged, trim_db = _guard_headroom(mix_l, mix_r, soft_clip, headroom_db)
    _write_stereo_wav16(output_path, ref_sr, mix_l, mix_r)
    peak = max((max(abs(s) for s in mix_l) if mix_l else 0.0), (max(abs(s) for s in mix_r) if mix_r else 0.0))
    return {
        "output_path": output_path,
        "sample_rate": ref_sr,
        "channels": 2,
        "active_track_count": len(loaded),
        "muted_track_count": len(tracks) - len(loaded),
        "frames": max_len,
        "duration_sec": round(max_len / float(ref_sr), 4),
        "output_peak_dbfs": _dbfs(peak),
        "headroom_guard_engaged": engaged,
        "trim_gain_db": trim_db,
    }


def measure_stereo_balance(input_path: str) -> dict[str, Any]:
    """Measure left/right RMS dBFS, balance offset, and mid/side energy ratio."""
    with wave.open(input_path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if channels != 2:
        raise ValueError(f"Expected a stereo (2-channel) WAV file (got {channels} channels).")
    if sampwidth != 2:
        raise ValueError(f"Expected 16-bit PCM WAV (got {sampwidth * 8}-bit).")
    total = len(raw) // 2
    ints = struct.unpack(f"<{total}h", raw)
    n = total // 2
    sq_l = sq_r = sq_m = sq_s = 0.0
    for i in range(0, total, 2):
        lf = ints[i] / 32768.0
        rf = ints[i + 1] / 32768.0
        mid = 0.5 * (lf + rf)
        side = 0.5 * (lf - rf)
        sq_l += lf * lf
        sq_r += rf * rf
        sq_m += mid * mid
        sq_s += side * side
    rms_l = math.sqrt(sq_l / n) if n else 0.0
    rms_r = math.sqrt(sq_r / n) if n else 0.0
    db_l = _dbfs(rms_l)
    db_r = _dbfs(rms_r)
    side_ratio = (sq_s / (sq_m + sq_s)) if (sq_m + sq_s) > 1e-12 else 0.0
    return {
        "input_path": input_path,
        "sample_rate": sample_rate,
        "frames": n,
        "left_rms_dbfs": db_l,
        "right_rms_dbfs": db_r,
        "balance_r_minus_l_db": round(db_r - db_l, 2),
        "side_energy_ratio": round(side_ratio, 4),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "pan_wav_stereo":
        return pan_wav_stereo(**args)
    if name == "mix_wav_stems":
        return mix_wav_stems(**args)
    if name == "compute_pan_law_gains":
        return compute_pan_law_gains(**args)
    if name == "measure_stereo_balance":
        return measure_stereo_balance(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Constant-Power Pan & Mix CLI")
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
