"""Pure-Python WAV Intro/Outro Ducking Mixer using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-podcast-intro-mix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "mix_with_ducking",
        "description": "Mix voice WAV over a background music bed with sidechain auto-ducking and attack/release smoothing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "voice_path": {"type": "string"},
                "music_path": {"type": "string"},
                "output_path": {"type": "string"},
                "music_base_db": {"type": "number", "default": -8.0},
                "duck_db": {"type": "number", "default": -14.0},
                "threshold_dbfs": {"type": "number", "default": -34.0},
                "attack_ms": {"type": "number", "default": 40.0},
                "release_ms": {"type": "number", "default": 280.0},
                "loop_music": {"type": "boolean", "default": True},
                "ceiling_dbfs": {"type": "number", "default": -1.0},
            },
            "required": ["voice_path", "music_path", "output_path"],
        },
    },
    {
        "name": "stitch_intro_outro",
        "description": "Stitch intro, main episode, and outro WAV files with overlap crossfades and peak limiting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "main_path": {"type": "string"},
                "output_path": {"type": "string"},
                "intro_path": {"type": "string"},
                "outro_path": {"type": "string"},
                "crossfade_ms": {"type": "number", "default": 600.0},
                "ceiling_dbfs": {"type": "number", "default": -1.0},
            },
            "required": ["main_path", "output_path"],
        },
    },
    {
        "name": "crossfade_wavs",
        "description": "Concatenate two WAV files using linear or equal-power crossfading.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "first_path": {"type": "string"},
                "second_path": {"type": "string"},
                "output_path": {"type": "string"},
                "crossfade_ms": {"type": "number", "default": 500.0},
                "curve": {"type": "string", "enum": ["equal_power", "linear"], "default": "equal_power"},
            },
            "required": ["first_path", "second_path", "output_path"],
        },
    },
    {
        "name": "apply_soft_limiter",
        "description": "Apply a tanh soft-knee peak limiter to a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "ceiling_dbfs": {"type": "number", "default": -1.0},
                "drive_db": {"type": "number", "default": 0.0},
            },
            "required": ["input_path", "output_path"],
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
        "duration_sec": round(n_frames / sr, 3),
        "peak_dbfs": round(_lin_to_db(peak), 2),
    }


def _match_channels(channels: list[list[float]], target_ch: int) -> list[list[float]]:
    if len(channels) == target_ch:
        return [list(c) for c in channels]
    if len(channels) == 1 and target_ch == 2:
        return [list(channels[0]), list(channels[0])]
    n_frames = len(channels[0])
    mono = [sum(channels[c][i] for c in range(len(channels))) / len(channels) for i in range(n_frames)]
    return [mono] if target_ch == 1 else [list(mono), list(mono)]


def _soft_limit_channels(channels: list[list[float]], ceiling_dbfs: float, drive_db: float = 0.0) -> tuple[list[list[float]], int]:
    ceil_lin = min(0.9999, _db_to_lin(ceiling_dbfs))
    drive = _db_to_lin(drive_db)
    limited_samples = 0
    out: list[list[float]] = []
    for ch in channels:
        buf: list[float] = []
        for s in ch:
            x = s * drive
            if abs(x) > ceil_lin * 0.85:
                y = ceil_lin * math.tanh(x / ceil_lin)
                limited_samples += 1
            else:
                y = x
            buf.append(y)
        out.append(buf)
    return out, limited_samples


def _crossfade_pair(
    first: list[list[float]],
    second: list[list[float]],
    sr: int,
    crossfade_ms: float,
    curve: str = "equal_power",
) -> list[list[float]]:
    n_ch = max(len(first), len(second))
    a = _match_channels(first, n_ch)
    b = _match_channels(second, n_ch)
    fade_len = int(round(sr * max(0.0, crossfade_ms) / 1000.0))
    fade_len = min(fade_len, len(a[0]), len(b[0]))

    result: list[list[float]] = []
    for c in range(n_ch):
        head = a[c][: len(a[c]) - fade_len]
        tail = b[c][fade_len:]
        mid: list[float] = []
        for i in range(fade_len):
            t = i / max(1, fade_len - 1) if fade_len > 1 else 0.5
            if curve == "linear":
                ga, gb = 1.0 - t, t
            else:
                ga = math.cos(t * math.pi * 0.5)
                gb = math.sin(t * math.pi * 0.5)
            mid.append(a[c][len(a[c]) - fade_len + i] * ga + b[c][i] * gb)
        result.append(head + mid + tail)
    return result


def mix_with_ducking(
    voice_path: str | Path,
    music_path: str | Path,
    output_path: str | Path,
    music_base_db: float = -8.0,
    duck_db: float = -14.0,
    threshold_dbfs: float = -34.0,
    attack_ms: float = 40.0,
    release_ms: float = 280.0,
    loop_music: bool = True,
    ceiling_dbfs: float = -1.0,
) -> dict[str, Any]:
    """Mix foreground voice over a music bed with sidechain auto-ducking."""
    voice, sr_v = _read_wav(voice_path)
    music, sr_m = _read_wav(music_path)
    if sr_v != sr_m:
        raise ValueError(f"Sample rate mismatch: voice={sr_v} Hz, music={sr_m} Hz.")

    n_ch = max(len(voice), len(music))
    v_ch = _match_channels(voice, n_ch)
    m_ch = _match_channels(music, n_ch)
    n_frames = len(v_ch[0])
    m_len = len(m_ch[0])

    base_gain = _db_to_lin(music_base_db)
    duck_gain = _db_to_lin(music_base_db + duck_db)
    thresh_lin = _db_to_lin(threshold_dbfs)
    att_coeff = math.exp(-1.0 / max(1.0, sr_v * max(1.0, attack_ms) / 1000.0))
    rel_coeff = math.exp(-1.0 / max(1.0, sr_v * max(1.0, release_ms) / 1000.0))

    env = base_gain
    duck_frames = 0
    mixed: list[list[float]] = [[] for _ in range(n_ch)]
    for i in range(n_frames):
        v_abs = max(abs(v_ch[c][i]) for c in range(n_ch))
        target_gain = duck_gain if v_abs >= thresh_lin else base_gain
        coeff = att_coeff if target_gain < env else rel_coeff
        env = coeff * env + (1.0 - coeff) * target_gain
        if env < base_gain * 0.85:
            duck_frames += 1

        for c in range(n_ch):
            if i < m_len:
                bed_sample = m_ch[c][i]
            elif loop_music and m_len > 0:
                bed_sample = m_ch[c][i % m_len]
            else:
                bed_sample = 0.0
            mixed[c].append(v_ch[c][i] + bed_sample * env)

    limited, limit_hits = _soft_limit_channels(mixed, ceiling_dbfs=ceiling_dbfs)
    meta = _write_wav(output_path, limited, sr_v)
    meta["ducked_ratio"] = round(duck_frames / max(1, n_frames), 4)
    meta["limiter_hits"] = limit_hits
    return meta


def crossfade_wavs(
    first_path: str | Path,
    second_path: str | Path,
    output_path: str | Path,
    crossfade_ms: float = 500.0,
    curve: str = "equal_power",
) -> dict[str, Any]:
    """Concatenate two WAV files with a linear or equal-power crossfade."""
    if curve not in ("equal_power", "linear"):
        raise ValueError(f"Unsupported crossfade curve: {curve}.")
    a, sr_a = _read_wav(first_path)
    b, sr_b = _read_wav(second_path)
    if sr_a != sr_b:
        raise ValueError(f"Sample rate mismatch: {sr_a} Hz vs {sr_b} Hz.")
    joined = _crossfade_pair(a, b, sr_a, crossfade_ms, curve=curve)
    meta = _write_wav(output_path, joined, sr_a)
    meta["curve"] = curve
    meta["crossfade_ms"] = float(crossfade_ms)
    return meta


def stitch_intro_outro(
    main_path: str | Path,
    output_path: str | Path,
    intro_path: str | Path | None = None,
    outro_path: str | Path | None = None,
    crossfade_ms: float = 600.0,
    ceiling_dbfs: float = -1.0,
) -> dict[str, Any]:
    """Stitch optional intro, main episode, and optional outro WAV files."""
    current, sr = _read_wav(main_path)
    parts = ["main"]
    if intro_path:
        intro, sr_i = _read_wav(intro_path)
        if sr_i != sr:
            raise ValueError(f"Intro sample rate mismatch: {sr_i} Hz vs {sr} Hz.")
        current = _crossfade_pair(intro, current, sr, crossfade_ms, curve="equal_power")
        parts.insert(0, "intro")
    if outro_path:
        outro, sr_o = _read_wav(outro_path)
        if sr_o != sr:
            raise ValueError(f"Outro sample rate mismatch: {sr_o} Hz vs {sr} Hz.")
        current = _crossfade_pair(current, outro, sr, crossfade_ms, curve="equal_power")
        parts.append("outro")
    limited, limit_hits = _soft_limit_channels(current, ceiling_dbfs=ceiling_dbfs)
    meta = _write_wav(output_path, limited, sr)
    meta["stitched_parts"] = parts
    meta["limiter_hits"] = limit_hits
    return meta


def apply_soft_limiter(
    input_path: str | Path,
    output_path: str | Path,
    ceiling_dbfs: float = -1.0,
    drive_db: float = 0.0,
) -> dict[str, Any]:
    """Apply a tanh soft-knee peak limiter to a WAV file."""
    channels, sr = _read_wav(input_path)
    limited, hits = _soft_limit_channels(channels, ceiling_dbfs=ceiling_dbfs, drive_db=drive_db)
    meta = _write_wav(output_path, limited, sr)
    meta["ceiling_dbfs"] = float(ceiling_dbfs)
    meta["limiter_hits"] = hits
    return meta


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-intro-mix."""
    args = arguments or {}
    if name == "mix_with_ducking":
        return mix_with_ducking(**args)
    if name == "stitch_intro_outro":
        return stitch_intro_outro(**args)
    if name == "crossfade_wavs":
        return crossfade_wavs(**args)
    if name == "apply_soft_limiter":
        return apply_soft_limiter(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Intro/Outro Ducking Mixer CLI")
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
