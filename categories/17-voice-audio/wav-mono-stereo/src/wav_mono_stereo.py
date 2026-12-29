"""WAV Channel Balance, Phase & Mid-Side Lab using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-mono-stereo"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_stereo_field",
        "description": "Compute L/R RMS balance, Pearson phase correlation, Mid/Side ratio, and mono compatibility.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "fold_to_mono_wav",
        "description": "Fold a stereo WAV to mono with phase-cancellation warning and optional right-channel polarity flip.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "invert_right_if_out_of_phase": {"type": "boolean", "default": True},
                "normalize_peak_dbfs": {"type": "number", "default": -1.0},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "correct_lr_balance",
        "description": "Balance left/right channel RMS levels (and optionally swap L/R) in a stereo WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "swap_lr": {"type": "boolean", "default": False},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "split_mid_side_wavs",
        "description": "Split a stereo WAV file into separate Mid and Side mono WAV stems.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "mid_output_path": {"type": "string"},
                "side_output_path": {"type": "string"},
            },
            "required": ["input_path", "mid_output_path", "side_output_path"],
        },
    },
]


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
    }


def _compute_stats(left: list[float], right: list[float]) -> dict[str, Any]:
    n = len(left)
    sum_l2 = sum(x * x for x in left)
    sum_r2 = sum(y * y for y in right)
    sum_lr = sum(x * y for x, y in zip(left, right))
    rms_l = math.sqrt(sum_l2 / n)
    rms_r = math.sqrt(sum_r2 / n)
    denom = math.sqrt(sum_l2 * sum_r2)
    corr = (sum_lr / denom) if denom > 0.0 else 0.0

    mid_e = sum(((x + y) * 0.5) ** 2 for x, y in zip(left, right))
    side_e = sum(((x - y) * 0.5) ** 2 for x, y in zip(left, right))
    total_e = mid_e + side_e
    width_index = (side_e / total_e) if total_e > 0.0 else 0.0
    ms_ratio_db = 10.0 * math.log10(mid_e / side_e) if (mid_e > 0.0 and side_e > 0.0) else (60.0 if mid_e > 0.0 else -60.0)
    balance_db = _lin_to_db(rms_r) - _lin_to_db(rms_l) if (rms_l > 0.0 and rms_r > 0.0) else 0.0

    if corr < -0.2:
        compat = "out_of_phase_cancel_risk"
    elif corr < 0.2:
        compat = "wide_stereo_caution"
    elif abs(balance_db) > 3.0:
        compat = "imbalanced_channels"
    elif width_index < 0.005:
        compat = "dual_mono"
    else:
        compat = "healthy_stereo"

    return {
        "rms_left_dbfs": round(_lin_to_db(rms_l), 2),
        "rms_right_dbfs": round(_lin_to_db(rms_r), 2),
        "lr_balance_db": round(balance_db, 2),
        "phase_correlation": round(corr, 4),
        "mid_side_ratio_db": round(ms_ratio_db, 2),
        "stereo_width_index": round(width_index, 4),
        "mono_compatibility": compat,
    }


def analyze_stereo_field(input_path: str | Path) -> dict[str, Any]:
    """Analyze stereo field balance, phase correlation, Mid/Side ratio, and compatibility."""
    channels, sr = _read_wav(input_path)
    if len(channels) == 1:
        rms = math.sqrt(sum(s * s for s in channels[0]) / len(channels[0]))
        return {
            "input_path": str(input_path),
            "sample_rate": sr,
            "channels": 1,
            "rms_mono_dbfs": round(_lin_to_db(rms), 2),
            "phase_correlation": 1.0,
            "stereo_width_index": 0.0,
            "mono_compatibility": "mono_source",
        }
    stats = _compute_stats(channels[0], channels[1])
    return {
        "input_path": str(input_path),
        "sample_rate": sr,
        "channels": len(channels),
        "frames": len(channels[0]),
        **stats,
    }


def fold_to_mono_wav(
    input_path: str | Path,
    output_path: str | Path,
    invert_right_if_out_of_phase: bool = True,
    normalize_peak_dbfs: float = -1.0,
) -> dict[str, Any]:
    """Fold stereo WAV safely to mono with optional polarity fix if out of phase."""
    channels, sr = _read_wav(input_path)
    polarity_flipped = False
    if len(channels) == 1:
        mono = list(channels[0])
    else:
        left, right = channels[0], channels[1]
        stats = _compute_stats(left, right)
        if invert_right_if_out_of_phase and stats["phase_correlation"] < -0.5:
            right = [-y for y in right]
            polarity_flipped = True
        mono = [(x + y) * 0.5 for x, y in zip(left, right)]

    peak = max((abs(s) for s in mono), default=0.0)
    if peak > 0.0:
        target = min(0.9999, math.pow(10.0, normalize_peak_dbfs / 20.0))
        scale = target / peak
        mono = [s * scale for s in mono]

    meta = _write_wav(output_path, [mono], sr)
    meta["polarity_flipped"] = polarity_flipped
    meta["peak_dbfs"] = round(_lin_to_db(max((abs(s) for s in mono), default=0.0)), 2)
    return meta


def correct_lr_balance(
    input_path: str | Path,
    output_path: str | Path,
    swap_lr: bool = False,
) -> dict[str, Any]:
    """Equalize left and right RMS levels and optionally swap L/R channels."""
    channels, sr = _read_wav(input_path)
    if len(channels) < 2:
        raise ValueError("correct_lr_balance requires a stereo WAV file (2 channels).")
    left, right = (list(channels[1]), list(channels[0])) if swap_lr else (list(channels[0]), list(channels[1]))
    rms_l = math.sqrt(sum(x * x for x in left) / len(left))
    rms_r = math.sqrt(sum(y * y for y in right) / len(right))
    if rms_l > 0.0 and rms_r > 0.0:
        target_rms = math.sqrt(rms_l * rms_r)
        gain_l = target_rms / rms_l
        gain_r = target_rms / rms_r
        left = [x * gain_l for x in left]
        right = [y * gain_r for y in right]
        peak = max(max(abs(x) for x in left), max(abs(y) for y in right))
        if peak > 0.99:
            s = 0.99 / peak
            left = [x * s for x in left]
            right = [y * s for y in right]
    meta = _write_wav(output_path, [left, right], sr)
    after = _compute_stats(left, right)
    meta["swapped_lr"] = bool(swap_lr)
    meta["after_lr_balance_db"] = after["lr_balance_db"]
    return meta


def split_mid_side_wavs(
    input_path: str | Path,
    mid_output_path: str | Path,
    side_output_path: str | Path,
) -> dict[str, Any]:
    """Export Mid ((L+R)/2) and Side ((L-R)/2) mono WAV stems."""
    channels, sr = _read_wav(input_path)
    if len(channels) < 2:
        raise ValueError("split_mid_side_wavs requires a stereo WAV file (2 channels).")
    left, right = channels[0], channels[1]
    mid = [(x + y) * 0.5 for x, y in zip(left, right)]
    side = [(x - y) * 0.5 for x, y in zip(left, right)]
    mid_meta = _write_wav(mid_output_path, [mid], sr)
    side_meta = _write_wav(side_output_path, [side], sr)
    return {
        "mid": mid_meta,
        "side": side_meta,
        "mid_rms_dbfs": round(_lin_to_db(math.sqrt(sum(s * s for s in mid) / len(mid))), 2),
        "side_rms_dbfs": round(_lin_to_db(math.sqrt(sum(s * s for s in side) / len(side))), 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for wav-mono-stereo."""
    args = arguments or {}
    if name == "analyze_stereo_field":
        return analyze_stereo_field(**args)
    if name == "fold_to_mono_wav":
        return fold_to_mono_wav(**args)
    if name == "correct_lr_balance":
        return correct_lr_balance(**args)
    if name == "split_mid_side_wavs":
        return split_mid_side_wavs(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="WAV Channel Balance, Phase & Mid-Side Lab CLI")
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
