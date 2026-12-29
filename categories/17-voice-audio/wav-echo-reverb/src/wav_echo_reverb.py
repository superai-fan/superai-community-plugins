"""Pure-Python PCM WAV delay, slapback echo, and parallel damped comb-filter reverb."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-echo-reverb"

_SUBDIVISIONS: dict[str, float] = {
    "1/1": 4.0,
    "1/2": 2.0,
    "1/2d": 3.0,
    "1/4": 1.0,
    "1/4d": 1.5,
    "1/4t": 2.0 / 3.0,
    "1/8": 0.5,
    "1/8d": 0.75,
    "1/8t": 1.0 / 3.0,
    "1/16": 0.25,
    "1/16t": 1.0 / 6.0,
}

DELAY_PRESETS: dict[str, dict[str, Any]] = {
    "voice_slapback": {
        "kind": "delay",
        "delay_ms": 95.0,
        "feedback": 0.15,
        "wet": 0.25,
        "mode": "feedforward",
    },
    "quarter_echo": {
        "kind": "delay",
        "delay_ms": 500.0,
        "feedback": 0.42,
        "wet": 0.35,
        "mode": "feedback",
    },
    "small_room": {
        "kind": "reverb",
        "room_size": 0.38,
        "damping": 0.45,
        "wet": 0.24,
    },
    "warm_hall": {
        "kind": "reverb",
        "room_size": 0.78,
        "damping": 0.35,
        "wet": 0.32,
    },
}

_COMB_BASE_DELAYS_MS = (29.7, 37.1, 41.1, 43.7)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "apply_delay_echo_wav",
        "description": "Apply feed-forward or feedback delay/echo to a PCM WAV file with wet/dry mix and soft-clip guard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "delay_ms": {"type": "number", "default": 250.0},
                "feedback": {"type": "number", "default": 0.35},
                "wet": {"type": "number", "default": 0.35},
                "mode": {"type": "string", "enum": ["feedback", "feedforward"], "default": "feedback"},
                "tail_ms": {"type": "number", "default": 500.0},
                "soft_clip": {"type": "boolean", "default": True},
                "headroom_db": {"type": "number", "default": -1.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "apply_comb_reverb_wav",
        "description": "Apply a 4-tap parallel damped feedback comb-filter reverb to a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "room_size": {"type": "number", "default": 0.5},
                "damping": {"type": "number", "default": 0.4},
                "wet": {"type": "number", "default": 0.25},
                "tail_ms": {"type": "number", "default": 600.0},
                "soft_clip": {"type": "boolean", "default": True},
                "headroom_db": {"type": "number", "default": -1.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "compute_tempo_delay_ms",
        "description": "Convert BPM and note subdivisions into exact millisecond delay times and echo decay estimates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bpm": {"type": "number"},
                "feedback": {"type": "number", "default": 0.4},
                "subdivisions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["bpm"],
        },
    },
    {
        "name": "list_delay_presets",
        "description": "List built-in slapback echo, delay, and comb-filter reverb presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _read_wav(path: str) -> tuple[int, int, int, list[list[float]]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth not in {1, 2}:
        raise ValueError(f"Only 8-bit and 16-bit PCM WAV are supported (got {sampwidth * 8}-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no audio channels.")
    per_ch: list[list[float]] = [[] for _ in range(channels)]
    if sampwidth == 2:
        count = len(raw) // 2
        ints = struct.unpack(f"<{count}h", raw)
        for i in range(0, count, channels):
            for ch in range(channels):
                per_ch[ch].append(ints[i + ch] / 32768.0)
    else:
        for i in range(0, len(raw), channels):
            for ch in range(channels):
                per_ch[ch].append((raw[i + ch] - 128) / 128.0)
    return sample_rate, channels, sampwidth, per_ch


def _write_wav(path: str, sample_rate: int, channels: int, sampwidth: int, per_ch: list[list[float]]) -> None:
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


def _stats(per_ch: list[list[float]]) -> tuple[float, float]:
    peak = 0.0
    sq = 0.0
    n = 0
    for ch in per_ch:
        for s in ch:
            a = abs(s)
            if a > peak:
                peak = a
            sq += s * s
        n += len(ch)
    if n == 0:
        return 0.0, 0.0
    return peak, math.sqrt(sq / n)


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _apply_soft_clip_and_guard(
    per_ch: list[list[float]],
    soft_clip: bool,
    headroom_db: float,
) -> tuple[list[list[float]], bool, float]:
    ceiling = 10.0 ** (float(headroom_db) / 20.0)
    peak, _ = _stats(per_ch)
    engaged = False
    out = per_ch
    if soft_clip and peak > ceiling and peak > 0.0:
        engaged = True
        norm = math.tanh(1.0)
        out = [[math.tanh(s / ceiling) * (ceiling / norm) if abs(s) > ceiling * 0.7 else s for s in ch] for ch in per_ch]
        peak2, _ = _stats(out)
        if peak2 > ceiling and peak2 > 0.0:
            scale = ceiling / peak2
            out = [[s * scale for s in ch] for ch in out]
            return out, True, round(20.0 * math.log10(scale), 2)
        return out, True, 0.0
    if not soft_clip and peak > ceiling and peak > 0.0:
        scale = ceiling / peak
        return [[s * scale for s in ch] for ch in out], True, round(20.0 * math.log10(scale), 2)
    return out, engaged, 0.0


def _delay_channel(samples: list[float], delay_samples: int, feedback: float, wet: float, mode: str, tail_samples: int) -> list[float]:
    total = len(samples) + max(0, tail_samples)
    buf = [0.0] * delay_samples
    idx = 0
    dry = 1.0 - wet
    out: list[float] = []
    for n in range(total):
        x = samples[n] if n < len(samples) else 0.0
        delayed = buf[idx]
        if mode == "feedback":
            buf[idx] = x + delayed * feedback
            y = x * dry + delayed * wet
        else:
            buf[idx] = x
            y = x * dry + delayed * wet * (1.0 + feedback)
        idx = (idx + 1) % delay_samples
        out.append(y)
    return out


def _comb_filter_channel(samples: list[float], delay_samples: int, feedback: float, damping: float, tail_samples: int) -> list[float]:
    total = len(samples) + max(0, tail_samples)
    buf = [0.0] * delay_samples
    idx = 0
    filter_store = 0.0
    out: list[float] = []
    for n in range(total):
        x = samples[n] if n < len(samples) else 0.0
        delayed = buf[idx]
        filter_store = delayed * (1.0 - damping) + filter_store * damping
        buf[idx] = x + filter_store * feedback
        idx = (idx + 1) % delay_samples
        out.append(delayed)
    return out


def list_delay_presets() -> dict[str, Any]:
    """Return built-in delay and comb-filter reverb presets."""
    return {"preset_count": len(DELAY_PRESETS), "presets": DELAY_PRESETS}


def compute_tempo_delay_ms(
    bpm: float,
    feedback: float = 0.4,
    subdivisions: list[str] | None = None,
) -> dict[str, Any]:
    """Compute BPM-synced delay times and approximate -60 dB tail durations."""
    tempo = float(bpm)
    if tempo <= 0.0 or tempo > 400.0:
        raise ValueError("bpm must be between 0 (exclusive) and 400.")
    fb = float(feedback)
    if not (0.0 <= fb < 0.99):
        raise ValueError("feedback must be in [0.0, 0.99).")
    keys = subdivisions if subdivisions is not None else ["1/4", "1/4d", "1/8", "1/8d", "1/8t", "1/16"]
    quarter_ms = 60_000.0 / tempo
    rows: list[dict[str, Any]] = []
    for key in keys:
        if key not in _SUBDIVISIONS:
            raise ValueError(f"Unsupported subdivision: {key}")
        d_ms = quarter_ms * _SUBDIVISIONS[key]
        if fb > 0.0:
            rt60_taps = math.log(0.001) / math.log(fb)
            rt60_ms = d_ms * rt60_taps
        else:
            rt60_taps = 1.0
            rt60_ms = d_ms
        rows.append(
            {
                "subdivision": key,
                "delay_ms": round(d_ms, 2),
                "repeats_to_minus60db": round(rt60_taps, 1),
                "rt60_tail_ms": round(rt60_ms, 1),
            }
        )
    return {"bpm": tempo, "feedback": fb, "timings": rows}


def apply_delay_echo_wav(
    input_path: str,
    output_path: str,
    delay_ms: float = 250.0,
    feedback: float = 0.35,
    wet: float = 0.35,
    mode: str = "feedback",
    tail_ms: float = 500.0,
    soft_clip: bool = True,
    headroom_db: float = -1.0,
) -> dict[str, Any]:
    """Process a PCM WAV file through a delay/echo line."""
    if mode not in {"feedback", "feedforward"}:
        raise ValueError(f"Unsupported delay mode: {mode}")
    d_ms = float(delay_ms)
    if d_ms < 1.0 or d_ms > 5000.0:
        raise ValueError("delay_ms must be between 1 and 5000.")
    fb = float(feedback)
    if not (0.0 <= fb < 0.98):
        raise ValueError("feedback must be in [0.0, 0.98).")
    wet_mix = float(wet)
    if not (0.0 <= wet_mix <= 1.0):
        raise ValueError("wet must be in [0.0, 1.0].")

    sr, channels, sampwidth, per_ch = _read_wav(input_path)
    delay_samples = max(1, int(round(sr * d_ms / 1000.0)))
    tail_samples = max(0, int(round(sr * float(tail_ms) / 1000.0)))
    in_peak, in_rms = _stats(per_ch)
    processed = [_delay_channel(ch, delay_samples, fb, wet_mix, mode, tail_samples) for ch in per_ch]
    guarded, clip_engaged, trim_db = _apply_soft_clip_and_guard(processed, soft_clip, headroom_db)
    out_peak, out_rms = _stats(guarded)
    _write_wav(output_path, sr, channels, sampwidth, guarded)

    in_frames = len(per_ch[0]) if per_ch else 0
    out_frames = len(guarded[0]) if guarded else 0
    return {
        "input_path": input_path,
        "output_path": output_path,
        "sample_rate": sr,
        "channels": channels,
        "mode": mode,
        "delay_ms": d_ms,
        "delay_samples": delay_samples,
        "input_frames": in_frames,
        "output_frames": out_frames,
        "input_peak_dbfs": _dbfs(in_peak),
        "input_rms_dbfs": _dbfs(in_rms),
        "output_peak_dbfs": _dbfs(out_peak),
        "output_rms_dbfs": _dbfs(out_rms),
        "headroom_guard_engaged": clip_engaged,
        "trim_gain_db": trim_db,
    }


def apply_comb_reverb_wav(
    input_path: str,
    output_path: str,
    room_size: float = 0.5,
    damping: float = 0.4,
    wet: float = 0.25,
    tail_ms: float = 600.0,
    soft_clip: bool = True,
    headroom_db: float = -1.0,
) -> dict[str, Any]:
    """Apply a 4-tap parallel damped feedback comb-filter reverb to a PCM WAV file."""
    rsize = float(room_size)
    damp = float(damping)
    wet_mix = float(wet)
    if not (0.05 <= rsize <= 0.98):
        raise ValueError("room_size must be in [0.05, 0.98].")
    if not (0.0 <= damp < 0.95):
        raise ValueError("damping must be in [0.0, 0.95).")
    if not (0.0 <= wet_mix <= 1.0):
        raise ValueError("wet must be in [0.0, 1.0].")

    sr, channels, sampwidth, per_ch = _read_wav(input_path)
    tail_samples = max(0, int(round(sr * float(tail_ms) / 1000.0)))
    in_peak, in_rms = _stats(per_ch)
    feedback = 0.35 + rsize * 0.53
    scale = 0.7 + rsize * 0.8
    dry = 1.0 - wet_mix
    tap_delays = [max(4, int(round(sr * (ms * scale) / 1000.0))) for ms in _COMB_BASE_DELAYS_MS]

    processed: list[list[float]] = []
    for ch_idx, ch in enumerate(per_ch):
        total = len(ch) + tail_samples
        wet_sum = [0.0] * total
        for t_idx, d_samp in enumerate(tap_delays):
            spread = d_samp + (ch_idx * (t_idx + 1) * 7)
            comb_out = _comb_filter_channel(ch, spread, feedback, damp, tail_samples)
            for i in range(total):
                wet_sum[i] += comb_out[i]
        inv_taps = 1.0 / len(tap_delays)
        mixed = [((ch[i] if i < len(ch) else 0.0) * dry) + (wet_sum[i] * inv_taps * wet_mix) for i in range(total)]
        processed.append(mixed)

    guarded, clip_engaged, trim_db = _apply_soft_clip_and_guard(processed, soft_clip, headroom_db)
    out_peak, out_rms = _stats(guarded)
    _write_wav(output_path, sr, channels, sampwidth, guarded)
    return {
        "input_path": input_path,
        "output_path": output_path,
        "sample_rate": sr,
        "channels": channels,
        "room_size": rsize,
        "damping": damp,
        "wet": wet_mix,
        "comb_taps_samples": tap_delays,
        "output_frames": len(guarded[0]) if guarded else 0,
        "input_peak_dbfs": _dbfs(in_peak),
        "input_rms_dbfs": _dbfs(in_rms),
        "output_peak_dbfs": _dbfs(out_peak),
        "output_rms_dbfs": _dbfs(out_rms),
        "headroom_guard_engaged": clip_engaged,
        "trim_gain_db": trim_db,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "apply_delay_echo_wav":
        return apply_delay_echo_wav(**args)
    if name == "apply_comb_reverb_wav":
        return apply_comb_reverb_wav(**args)
    if name == "compute_tempo_delay_ms":
        return compute_tempo_delay_ms(**args)
    if name == "list_delay_presets":
        return list_delay_presets()
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Delay/Echo & Comb Reverb CLI")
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
