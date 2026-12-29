"""Pure-Python WAV Noise Gate & Soft-Knee Compressor using only stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-noise-gate"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_noise_gate",
        "description": "Apply an envelope-follower noise gate with threshold, attack, hold, release, and floor_db.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "threshold_dbfs": {"type": "number", "default": -38.0},
                "floor_db": {"type": "number", "default": -24.0},
                "attack_ms": {"type": "number", "default": 5.0},
                "hold_ms": {"type": "number", "default": 80.0},
                "release_ms": {"type": "number", "default": 180.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "apply_compressor",
        "description": "Apply a soft-knee dynamic range compressor with ratio, knee, attack, release, and makeup gain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "threshold_dbfs": {"type": "number", "default": -18.0},
                "ratio": {"type": "number", "default": 3.5},
                "knee_db": {"type": "number", "default": 6.0},
                "attack_ms": {"type": "number", "default": 10.0},
                "release_ms": {"type": "number", "default": 140.0},
                "makeup_db": {"type": "number", "default": 2.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "process_voice_dynamics",
        "description": "Run a voice cleanup chain: noise gate -> soft-knee compressor -> peak clamp.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "gate_threshold_dbfs": {"type": "number", "default": -38.0},
                "gate_floor_db": {"type": "number", "default": -20.0},
                "comp_threshold_dbfs": {"type": "number", "default": -18.0},
                "comp_ratio": {"type": "number", "default": 3.0},
                "makeup_db": {"type": "number", "default": 2.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "measure_dynamics_profile",
        "description": "Measure peak, RMS, crest factor, noise-floor percentile, and suggest a gate threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "window_ms": {"type": "number", "default": 20.0},
            },
            "required": ["input_path"],
        },
    },
]


def _db_to_lin(db: float) -> float:
    return math.pow(10.0, db / 20.0)


def _lin_to_db(val: float) -> float:
    if val <= 0.0:
        return -120.0
    return max(-120.0, 20.0 * math.log10(val))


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
    return {
        "output_path": str(out_path),
        "sample_rate": sr,
        "channels": n_ch,
        "frames": n_frames,
        "peak_dbfs": round(_lin_to_db(peak), 2),
    }


def _gate_channels(
    channels: list[list[float]],
    sr: int,
    threshold_dbfs: float,
    floor_db: float,
    attack_ms: float,
    hold_ms: float,
    release_ms: float,
) -> tuple[list[list[float]], float]:
    n_ch = len(channels)
    n_frames = len(channels[0])
    thresh = _db_to_lin(threshold_dbfs)
    floor_lin = _db_to_lin(min(0.0, floor_db))
    att_c = math.exp(-1.0 / max(1.0, sr * max(0.5, attack_ms) / 1000.0))
    rel_c = math.exp(-1.0 / max(1.0, sr * max(1.0, release_ms) / 1000.0))
    hold_frames = max(0, int(round(sr * max(0.0, hold_ms) / 1000.0)))

    gain = floor_lin
    hold_left = 0
    gated_count = 0
    out: list[list[float]] = [[] for _ in range(n_ch)]
    for i in range(n_frames):
        level = max(abs(channels[c][i]) for c in range(n_ch))
        if level >= thresh:
            target = 1.0
            hold_left = hold_frames
        elif hold_left > 0:
            target = 1.0
            hold_left -= 1
        else:
            target = floor_lin
        coeff = att_c if target > gain else rel_c
        gain = coeff * gain + (1.0 - coeff) * target
        if gain < 0.85:
            gated_count += 1
        for c in range(n_ch):
            out[c].append(channels[c][i] * gain)
    return out, round(gated_count / max(1, n_frames), 4)


def _compress_channels(
    channels: list[list[float]],
    sr: int,
    threshold_dbfs: float,
    ratio: float,
    knee_db: float,
    attack_ms: float,
    release_ms: float,
    makeup_db: float,
) -> tuple[list[list[float]], dict[str, float]]:
    if ratio < 1.0:
        raise ValueError("Compression ratio must be >= 1.0.")
    n_ch = len(channels)
    n_frames = len(channels[0])
    att_c = math.exp(-1.0 / max(1.0, sr * max(0.5, attack_ms) / 1000.0))
    rel_c = math.exp(-1.0 / max(1.0, sr * max(1.0, release_ms) / 1000.0))
    half_knee = max(0.0, knee_db) / 2.0
    slope = 1.0 - 1.0 / ratio
    makeup_lin = _db_to_lin(makeup_db)

    env_gr_db = 0.0
    gr_sum = 0.0
    gr_max = 0.0
    out: list[list[float]] = [[] for _ in range(n_ch)]
    for i in range(n_frames):
        level = max(abs(channels[c][i]) for c in range(n_ch))
        in_db = _lin_to_db(level)
        over = in_db - threshold_dbfs
        if knee_db > 0.0 and -half_knee < over < half_knee:
            target_gr = slope * ((over + half_knee) ** 2) / (2.0 * knee_db)
        elif over >= half_knee:
            target_gr = slope * over
        else:
            target_gr = 0.0
        coeff = att_c if target_gr > env_gr_db else rel_c
        env_gr_db = coeff * env_gr_db + (1.0 - coeff) * target_gr
        gr_sum += env_gr_db
        if env_gr_db > gr_max:
            gr_max = env_gr_db
        gain = _db_to_lin(-env_gr_db) * makeup_lin
        for c in range(n_ch):
            out[c].append(max(-0.9999, min(0.9999, channels[c][i] * gain)))
    return out, {
        "avg_gain_reduction_db": round(gr_sum / max(1, n_frames), 2),
        "max_gain_reduction_db": round(gr_max, 2),
    }


def apply_noise_gate(
    input_path: str | Path,
    output_path: str | Path,
    threshold_dbfs: float = -38.0,
    floor_db: float = -24.0,
    attack_ms: float = 5.0,
    hold_ms: float = 80.0,
    release_ms: float = 180.0,
) -> dict[str, Any]:
    """Apply an envelope-follower noise gate to a WAV file."""
    channels, sr = _read_wav(input_path)
    gated, gated_ratio = _gate_channels(channels, sr, threshold_dbfs, floor_db, attack_ms, hold_ms, release_ms)
    meta = _write_wav(output_path, gated, sr)
    meta["gated_ratio"] = gated_ratio
    meta["threshold_dbfs"] = float(threshold_dbfs)
    return meta


def apply_compressor(
    input_path: str | Path,
    output_path: str | Path,
    threshold_dbfs: float = -18.0,
    ratio: float = 3.5,
    knee_db: float = 6.0,
    attack_ms: float = 10.0,
    release_ms: float = 140.0,
    makeup_db: float = 2.0,
) -> dict[str, Any]:
    """Apply a soft-knee dynamic range compressor to a WAV file."""
    channels, sr = _read_wav(input_path)
    comp, stats = _compress_channels(channels, sr, threshold_dbfs, ratio, knee_db, attack_ms, release_ms, makeup_db)
    meta = _write_wav(output_path, comp, sr)
    meta.update(stats)
    meta["ratio"] = float(ratio)
    return meta


def process_voice_dynamics(
    input_path: str | Path,
    output_path: str | Path,
    gate_threshold_dbfs: float = -38.0,
    gate_floor_db: float = -20.0,
    comp_threshold_dbfs: float = -18.0,
    comp_ratio: float = 3.0,
    makeup_db: float = 2.0,
) -> dict[str, Any]:
    """Chain noise gate -> soft-knee compressor over a voice WAV."""
    channels, sr = _read_wav(input_path)
    gated, gated_ratio = _gate_channels(channels, sr, gate_threshold_dbfs, gate_floor_db, 5.0, 80.0, 180.0)
    comp, gr_stats = _compress_channels(gated, sr, comp_threshold_dbfs, comp_ratio, 6.0, 10.0, 140.0, makeup_db)
    meta = _write_wav(output_path, comp, sr)
    meta["gated_ratio"] = gated_ratio
    meta.update(gr_stats)
    return meta


def measure_dynamics_profile(input_path: str | Path, window_ms: float = 20.0) -> dict[str, Any]:
    """Measure WAV peak, RMS, crest factor, quiet floor, and recommended gate threshold."""
    channels, sr = _read_wav(input_path)
    flat = [s for ch in channels for s in ch]
    peak = max(abs(s) for s in flat)
    rms = math.sqrt(sum(s * s for s in flat) / len(flat))
    win = max(1, int(round(sr * max(5.0, window_ms) / 1000.0)))
    n_frames = len(channels[0])
    win_dbs: list[float] = []
    for start in range(0, n_frames, win):
        end = min(n_frames, start + win)
        sq = sum(sum(ch[i] * ch[i] for i in range(start, end)) for ch in channels)
        cnt = max(1, (end - start) * len(channels))
        win_dbs.append(_lin_to_db(math.sqrt(sq / cnt)))
    win_dbs.sort()
    p10 = win_dbs[int(0.10 * (len(win_dbs) - 1))] if win_dbs else -120.0
    p90 = win_dbs[int(0.90 * (len(win_dbs) - 1))] if win_dbs else -120.0
    suggested_gate = round(min(-18.0, max(-60.0, p10 + 8.0)), 1)
    return {
        "sample_rate": sr,
        "channels": len(channels),
        "peak_dbfs": round(_lin_to_db(peak), 2),
        "rms_dbfs": round(_lin_to_db(rms), 2),
        "crest_factor_db": round(_lin_to_db(peak) - _lin_to_db(rms), 2) if rms > 0 else 0.0,
        "noise_floor_p10_dbfs": round(p10, 2),
        "active_level_p90_dbfs": round(p90, 2),
        "dynamic_span_db": round(max(0.0, p90 - p10), 2),
        "suggested_gate_threshold_dbfs": suggested_gate,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for wav-noise-gate."""
    args = arguments or {}
    if name == "apply_noise_gate":
        return apply_noise_gate(**args)
    if name == "apply_compressor":
        return apply_compressor(**args)
    if name == "process_voice_dynamics":
        return process_voice_dynamics(**args)
    if name == "measure_dynamics_profile":
        return measure_dynamics_profile(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Noise Gate & Compressor CLI")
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
