"""Seamless Audio Loop Point & Click Auditor using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-loop-seam-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_loop_seam",
        "description": "Audit amplitude step, slope/phase continuity, and RMS balance at a WAV loop seam.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "loop_start_ms": {"type": "number"},
                "loop_end_ms": {"type": "number"},
                "max_step": {"type": "number", "default": 0.02},
                "max_slope_diff": {"type": "number", "default": 0.03},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "find_best_loop_points",
        "description": "Search near target boundaries for zero-crossing, phase-aligned loop points minimizing click energy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "target_start_ms": {"type": "number", "default": 0.0},
                "target_end_ms": {"type": "number"},
                "search_window_ms": {"type": "number", "default": 80.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "render_seamless_loop",
        "description": "Apply equal-power tail-to-head crossfade to produce a seamless loopable WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "crossfade_ms": {"type": "number", "default": 60.0},
                "repeats": {"type": "integer", "default": 1},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "measure_seam_clicks",
        "description": "Compare loop-seam derivative spike against internal waveform derivative percentiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "loop_start_ms": {"type": "number"},
                "loop_end_ms": {"type": "number"},
            },
            "required": ["input_path"],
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
    if not per_ch or len(per_ch[0]) < 8:
        raise ValueError("WAV file must contain at least 8 frames.")
    return per_ch, sr


def _write_wav(path: str | Path, channels: list[list[float]], sr: int) -> dict[str, Any]:
    n_ch = len(channels)
    n_frames = len(channels[0])
    interleaved: list[int] = []
    for i in range(n_frames):
        for c in range(n_ch):
            s = max(-1.0, min(1.0, channels[c][i]))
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
        "duration_ms": round(n_frames * 1000.0 / sr, 2),
    }


def _mono(channels: list[list[float]]) -> list[float]:
    if len(channels) == 1:
        return channels[0]
    n_ch = len(channels)
    return [sum(channels[c][i] for c in range(n_ch)) / n_ch for i in range(len(channels[0]))]


def _resolve_bounds(
    n_frames: int,
    sr: int,
    loop_start_ms: float | None,
    loop_end_ms: float | None,
) -> tuple[int, int]:
    s_idx = 0 if loop_start_ms is None else max(0, min(n_frames - 4, int(round(sr * loop_start_ms / 1000.0))))
    e_idx = n_frames - 1 if loop_end_ms is None else max(s_idx + 4, min(n_frames - 1, int(round(sr * loop_end_ms / 1000.0))))
    return s_idx, e_idx


def _rms_db(samples: list[float]) -> float:
    if not samples:
        return -120.0
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    if rms <= 0.0:
        return -120.0
    return max(-120.0, 20.0 * math.log10(rms))


def audit_loop_seam(
    input_path: str | Path,
    loop_start_ms: float | None = None,
    loop_end_ms: float | None = None,
    max_step: float = 0.02,
    max_slope_diff: float = 0.03,
) -> dict[str, Any]:
    """Evaluate amplitude jump, slope/phase continuity, and RMS balance at a loop seam."""
    channels, sr = _read_wav(input_path)
    mono = _mono(channels)
    s_idx, e_idx = _resolve_bounds(len(mono), sr, loop_start_ms, loop_end_ms)

    start_val = mono[s_idx]
    end_val = mono[e_idx]
    step_jump = abs(start_val - end_val)
    slope_start = mono[min(len(mono) - 1, s_idx + 1)] - start_val
    slope_end = end_val - mono[max(0, e_idx - 1)]
    slope_diff = abs(slope_start - slope_end)
    phase_match = (slope_start * slope_end) >= 0.0

    win = min(len(mono) // 4, max(16, int(round(sr * 0.025))))
    head_db = _rms_db(mono[s_idx : s_idx + win])
    tail_db = _rms_db(mono[max(0, e_idx - win + 1) : e_idx + 1])
    rms_delta_db = abs(head_db - tail_db)

    issues: list[dict[str, str]] = []
    if step_jump > max_step:
        issues.append({"severity": "error", "code": "amplitude_step_click", "detail": f"step={step_jump:.4f}>{max_step}"})
    if slope_diff > max_slope_diff:
        issues.append({"severity": "warning", "code": "slope_discontinuity", "detail": f"diff={slope_diff:.4f}>{max_slope_diff}"})
    if not phase_match and (abs(slope_start) > 0.01 or abs(slope_end) > 0.01):
        issues.append({"severity": "warning", "code": "phase_reversal", "detail": "Opposite slopes across seam."})
    if rms_delta_db > 6.0:
        issues.append({"severity": "warning", "code": "energy_mismatch", "detail": f"rms_delta={rms_delta_db:.2f}dB"})

    score = max(0, int(round(100 - min(60.0, step_jump * 250.0) - min(25.0, slope_diff * 200.0) - min(15.0, rms_delta_db))))
    return {
        "sample_rate": sr,
        "loop_start_ms": round(s_idx * 1000.0 / sr, 2),
        "loop_end_ms": round(e_idx * 1000.0 / sr, 2),
        "step_jump": round(step_jump, 5),
        "slope_diff": round(slope_diff, 5),
        "phase_aligned": phase_match,
        "head_rms_dbfs": round(head_db, 2),
        "tail_rms_dbfs": round(tail_db, 2),
        "rms_delta_db": round(rms_delta_db, 2),
        "seam_score": score,
        "passed": not any(i["severity"] == "error" for i in issues),
        "issues": issues,
    }


def find_best_loop_points(
    input_path: str | Path,
    target_start_ms: float = 0.0,
    target_end_ms: float | None = None,
    search_window_ms: float = 80.0,
) -> dict[str, Any]:
    """Find zero-crossing, slope-matched loop boundaries near target times."""
    channels, sr = _read_wav(input_path)
    mono = _mono(channels)
    n = len(mono)
    t_s, t_e = _resolve_bounds(n, sr, target_start_ms, target_end_ms)
    win = max(8, int(round(sr * search_window_ms / 1000.0)))

    s_candidates: list[int] = []
    for i in range(max(1, t_s), min(n - 2, t_s + win)):
        if mono[i - 1] <= 0.0 <= mono[i] or mono[i - 1] >= 0.0 >= mono[i]:
            s_candidates.append(i)
    if not s_candidates:
        s_candidates = list(range(max(1, t_s), min(n - 2, t_s + win), max(1, win // 32)))[:32]

    e_candidates: list[int] = []
    e_lo = max(t_s + 4, t_e - win)
    for j in range(e_lo, min(n - 1, t_e + 1)):
        if mono[j - 1] <= 0.0 <= mono[j] or mono[j - 1] >= 0.0 >= mono[j]:
            e_candidates.append(j)
    if not e_candidates:
        e_candidates = list(range(e_lo, min(n - 1, t_e + 1), max(1, win // 32)))[:32]

    # Cap search grid for fast deterministic execution.
    if len(s_candidates) > 64:
        step = max(1, len(s_candidates) // 64)
        s_candidates = s_candidates[::step][:64]
    if len(e_candidates) > 64:
        step = max(1, len(e_candidates) // 64)
        e_candidates = e_candidates[::step][:64]

    best_cost = 1e18
    best_pair = (t_s, t_e)
    for s_idx in s_candidates:
        sv = mono[s_idx]
        ss = mono[s_idx + 1] - sv
        for e_idx in e_candidates:
            if e_idx <= s_idx + 16:
                continue
            ev = mono[e_idx]
            es = ev - mono[e_idx - 1]
            cost = abs(sv - ev) * 3.0 + abs(ss - es) * 2.0 + (0.05 if ss * es < 0 else 0.0)
            if cost < best_cost:
                best_cost = cost
                best_pair = (s_idx, e_idx)

    bs, be = best_pair
    return {
        "best_start_frame": bs,
        "best_end_frame": be,
        "best_start_ms": round(bs * 1000.0 / sr, 2),
        "best_end_ms": round(be * 1000.0 / sr, 2),
        "loop_duration_ms": round((be - bs) * 1000.0 / sr, 2),
        "seam_step": round(abs(mono[bs] - mono[be]), 5),
        "seam_slope_diff": round(abs((mono[bs + 1] - mono[bs]) - (mono[be] - mono[be - 1])), 5),
    }


def render_seamless_loop(
    input_path: str | Path,
    output_path: str | Path,
    crossfade_ms: float = 60.0,
    repeats: int = 1,
) -> dict[str, Any]:
    """Fold tail into head with an equal-power crossfade to produce a seamless loop WAV."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1.")
    channels, sr = _read_wav(input_path)
    n_ch = len(channels)
    n_frames = len(channels[0])
    fade_len = min(n_frames // 3, max(0, int(round(sr * max(0.0, crossfade_ms) / 1000.0))))

    loop_ch: list[list[float]] = []
    for c in range(n_ch):
        data = channels[c]
        if fade_len <= 1:
            loop_ch.append(list(data))
            continue
        body_len = n_frames - fade_len
        out = [0.0] * body_len
        for i in range(fade_len):
            t = i / (fade_len - 1)
            fade_in = math.sin(t * math.pi * 0.5)
            fade_out = math.cos(t * math.pi * 0.5)
            out[i] = data[i] * fade_in + data[body_len + i] * fade_out
        for i in range(fade_len, body_len):
            out[i] = data[i]
        loop_ch.append(out)

    repeated = [ch * int(repeats) for ch in loop_ch]
    meta = _write_wav(output_path, repeated, sr)
    meta["crossfade_ms"] = float(crossfade_ms)
    meta["repeats"] = int(repeats)
    return meta


def measure_seam_clicks(
    input_path: str | Path,
    loop_start_ms: float | None = None,
    loop_end_ms: float | None = None,
) -> dict[str, Any]:
    """Compare loop-seam derivative spike against internal waveform derivative distribution."""
    channels, sr = _read_wav(input_path)
    mono = _mono(channels)
    s_idx, e_idx = _resolve_bounds(len(mono), sr, loop_start_ms, loop_end_ms)
    seam_delta = abs(mono[s_idx] - mono[e_idx])
    internal = sorted(abs(mono[i] - mono[i - 1]) for i in range(s_idx + 1, e_idx + 1))
    p99 = internal[int(0.99 * (len(internal) - 1))] if internal else 0.0
    max_int = internal[-1] if internal else 0.0
    ratio = (seam_delta / p99) if p99 > 1e-6 else (0.0 if seam_delta < 1e-4 else 999.0)
    return {
        "seam_delta": round(seam_delta, 5),
        "internal_p99_delta": round(p99, 5),
        "internal_max_delta": round(max_int, 5),
        "click_ratio_vs_p99": round(ratio, 2),
        "likely_audible_click": ratio > 2.5 and seam_delta > 0.02,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for wav-loop-seam-qa."""
    args = arguments or {}
    if name == "audit_loop_seam":
        return audit_loop_seam(**args)
    if name == "find_best_loop_points":
        return find_best_loop_points(**args)
    if name == "render_seamless_loop":
        return render_seamless_loop(**args)
    if name == "measure_seam_clicks":
        return measure_seam_clicks(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seamless Audio Loop Point & Click Auditor CLI")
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
