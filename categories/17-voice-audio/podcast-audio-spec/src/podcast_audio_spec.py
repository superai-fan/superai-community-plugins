"""Pure-Python WAV broadcast delivery specification validator for Apple/Spotify/EBU profiles."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-podcast-audio-spec"

DELIVERY_PROFILES: dict[str, dict[str, Any]] = {
    "apple_podcasts": {
        "label": "Apple Podcasts Master",
        "allowed_sample_rates": [44100, 48000],
        "allowed_bit_depths": [16, 24],
        "allowed_channels": [1, 2],
        "max_peak_dbfs": -1.0,
        "target_rms_min_dbfs": -24.0,
        "target_rms_max_dbfs": -12.0,
        "max_head_silence_sec": 3.0,
        "max_tail_silence_sec": 5.0,
        "max_dc_offset": 0.01,
        "min_duration_sec": 1.0,
        "max_duration_sec": 14400.0,
    },
    "spotify_podcast": {
        "label": "Spotify Podcast Spec",
        "allowed_sample_rates": [44100, 48000],
        "allowed_bit_depths": [16, 24],
        "allowed_channels": [1, 2],
        "max_peak_dbfs": -1.0,
        "target_rms_min_dbfs": -20.0,
        "target_rms_max_dbfs": -11.0,
        "max_head_silence_sec": 2.5,
        "max_tail_silence_sec": 4.0,
        "max_dc_offset": 0.01,
        "min_duration_sec": 1.0,
        "max_duration_sec": 14400.0,
    },
    "ebu_broadcast": {
        "label": "EBU R128 Broadcast WAV",
        "allowed_sample_rates": [48000],
        "allowed_bit_depths": [24, 16],
        "allowed_channels": [2],
        "max_peak_dbfs": -1.0,
        "target_rms_min_dbfs": -27.0,
        "target_rms_max_dbfs": -18.0,
        "max_head_silence_sec": 2.0,
        "max_tail_silence_sec": 3.0,
        "max_dc_offset": 0.005,
        "min_duration_sec": 1.0,
        "max_duration_sec": 21600.0,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_delivery_profile",
        "description": "Validate a PCM WAV file against Apple Podcasts, Spotify, or EBU R128 delivery specifications.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "profile": {"type": "string", "enum": sorted(DELIVERY_PROFILES.keys()), "default": "apple_podcasts"},
                "silence_threshold_dbfs": {"type": "number", "default": -50.0},
                "overrides": {"type": "object"},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "inspect_wav_header_and_stats",
        "description": "Inspect WAV header properties, peak/RMS dBFS, clipping count, DC offset, and leading/trailing silence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "silence_threshold_dbfs": {"type": "number", "default": -50.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "compare_wav_against_profiles",
        "description": "Evaluate a WAV file against every built-in delivery specification profile in one call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "silence_threshold_dbfs": {"type": "number", "default": -50.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "list_delivery_profiles",
        "description": "Return built-in Apple Podcasts, Spotify, and EBU R128 delivery specification thresholds.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _decode_pcm_frames(raw: bytes, sampwidth: int, channels: int) -> list[list[float]]:
    if sampwidth not in {1, 2, 3}:
        raise ValueError(f"Unsupported PCM sample width: {sampwidth * 8}-bit (expected 8, 16, or 24-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no audio channels.")
    per_ch: list[list[float]] = [[] for _ in range(channels)]
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            for ch in range(channels):
                per_ch[ch].append(ints[i + ch] / 32768.0)
    elif sampwidth == 1:
        for i in range(0, len(raw), channels):
            for ch in range(channels):
                per_ch[ch].append((raw[i + ch] - 128) / 128.0)
    else:
        frame_bytes = 3 * channels
        nframes = len(raw) // frame_bytes
        for f_idx in range(nframes):
            base = f_idx * frame_bytes
            for ch in range(channels):
                off = base + ch * 3
                b0, b1, b2 = raw[off], raw[off + 1], raw[off + 2]
                val = b0 | (b1 << 8) | (b2 << 16)
                if val & 0x800000:
                    val -= 0x1000000
                per_ch[ch].append(val / 8388608.0)
    return per_ch


def _compute_head_tail_silence(
    per_ch: list[list[float]],
    sample_rate: int,
    silence_threshold_dbfs: float,
) -> tuple[float, float]:
    nframes = len(per_ch[0]) if per_ch else 0
    if nframes == 0:
        return 0.0, 0.0
    threshold = 10.0 ** (float(silence_threshold_dbfs) / 20.0)
    channels = len(per_ch)
    first_active = -1
    for i in range(nframes):
        if any(abs(per_ch[ch][i]) > threshold for ch in range(channels)):
            first_active = i
            break
    if first_active < 0:
        total_sec = round(nframes / float(sample_rate), 4)
        return total_sec, total_sec

    last_active = first_active
    for i in range(nframes - 1, first_active - 1, -1):
        if any(abs(per_ch[ch][i]) > threshold for ch in range(channels)):
            last_active = i
            break
    head_sec = first_active / float(sample_rate)
    tail_sec = max(0, (nframes - 1 - last_active)) / float(sample_rate)
    return round(head_sec, 4), round(tail_sec, 4)


def inspect_wav_header_and_stats(
    input_path: str,
    silence_threshold_dbfs: float = -50.0,
) -> dict[str, Any]:
    """Read a PCM WAV file and compute format, level, clipping, DC, and silence metrics."""
    with wave.open(input_path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    per_ch = _decode_pcm_frames(raw, sampwidth, channels)
    peak = 0.0
    sq_sum = 0.0
    dc_sum = 0.0
    clipped = 0
    total_samples = 0
    for ch in per_ch:
        for s in ch:
            a = abs(s)
            if a > peak:
                peak = a
            if a >= 0.999:
                clipped += 1
            sq_sum += s * s
            dc_sum += s
        total_samples += len(ch)

    rms = math.sqrt(sq_sum / total_samples) if total_samples else 0.0
    dc_offset = (dc_sum / total_samples) if total_samples else 0.0
    peak_dbfs = _dbfs(peak)
    rms_dbfs = _dbfs(rms)
    crest_db = round(peak_dbfs - rms_dbfs, 2) if total_samples and rms > 1e-12 else 0.0
    head_sil, tail_sil = _compute_head_tail_silence(per_ch, sample_rate, silence_threshold_dbfs)
    duration_sec = round(nframes / float(sample_rate), 4) if sample_rate else 0.0

    return {
        "input_path": input_path,
        "sample_rate": sample_rate,
        "bit_depth": sampwidth * 8,
        "channels": channels,
        "frames": nframes,
        "duration_sec": duration_sec,
        "peak_dbfs": peak_dbfs,
        "rms_dbfs": rms_dbfs,
        "crest_factor_db": crest_db,
        "dc_offset": round(dc_offset, 6),
        "clipped_samples": clipped,
        "head_silence_sec": head_sil,
        "tail_silence_sec": tail_sil,
        "silence_threshold_dbfs": float(silence_threshold_dbfs),
    }


def _evaluate_stats_against_spec(stats: dict[str, Any], profile_name: str, spec: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add_check(code: str, passed: bool, severity: str, actual: Any, expected: Any, hint: str) -> None:
        checks.append(
            {
                "code": code,
                "passed": passed,
                "severity": "ok" if passed else severity,
                "actual": actual,
                "expected": expected,
                "hint": "" if passed else hint,
            }
        )

    sr_ok = stats["sample_rate"] in spec["allowed_sample_rates"]
    add_check(
        "sample_rate", sr_ok, "error", stats["sample_rate"], spec["allowed_sample_rates"],
        "Resample audio to a supported delivery sample rate.",
    )
    bd_ok = stats["bit_depth"] in spec["allowed_bit_depths"]
    add_check(
        "bit_depth", bd_ok, "error", stats["bit_depth"], spec["allowed_bit_depths"],
        "Export WAV at 16-bit or 24-bit PCM.",
    )
    ch_ok = stats["channels"] in spec["allowed_channels"]
    add_check(
        "channels", ch_ok, "error", stats["channels"], spec["allowed_channels"],
        "Adjust channel layout (mono/stereo) to match target platform.",
    )
    dur_ok = spec["min_duration_sec"] <= stats["duration_sec"] <= spec["max_duration_sec"]
    add_check(
        "duration_sec", dur_ok, "error", stats["duration_sec"], [spec["min_duration_sec"], spec["max_duration_sec"]],
        "Trim or verify episode duration bounds.",
    )
    peak_ok = stats["peak_dbfs"] <= spec["max_peak_dbfs"]
    add_check(
        "max_peak_dbfs", peak_ok, "error", stats["peak_dbfs"], f"<= {spec['max_peak_dbfs']}",
        "Apply peak limiter to maintain required headroom.",
    )
    clip_ok = stats["clipped_samples"] == 0
    add_check(
        "clipping", clip_ok, "error", stats["clipped_samples"], 0,
        "Reduce gain before limiting to eliminate digital clipping.",
    )
    rms_ok = spec["target_rms_min_dbfs"] <= stats["rms_dbfs"] <= spec["target_rms_max_dbfs"]
    add_check(
        "rms_level", rms_ok, "warning", stats["rms_dbfs"], [spec["target_rms_min_dbfs"], spec["target_rms_max_dbfs"]],
        "Normalize speech loudness closer to target window.",
    )
    dc_ok = abs(stats["dc_offset"]) <= spec["max_dc_offset"]
    add_check(
        "dc_offset", dc_ok, "warning", stats["dc_offset"], f"|x| <= {spec['max_dc_offset']}",
        "Apply a sub-sonic highpass filter (~20-40 Hz) to remove DC offset.",
    )
    head_ok = stats["head_silence_sec"] <= spec["max_head_silence_sec"]
    add_check(
        "head_silence_sec", head_ok, "warning", stats["head_silence_sec"], f"<= {spec['max_head_silence_sec']}",
        "Trim excessive leading silence before the opening line.",
    )
    tail_ok = stats["tail_silence_sec"] <= spec["max_tail_silence_sec"]
    add_check(
        "tail_silence_sec", tail_ok, "warning", stats["tail_silence_sec"], f"<= {spec['max_tail_silence_sec']}",
        "Trim excessive trailing silence after the outro.",
    )

    err_count = sum(1 for c in checks if not c["passed"] and c["severity"] == "error")
    warn_count = sum(1 for c in checks if not c["passed"] and c["severity"] == "warning")
    return {
        "profile": profile_name,
        "label": spec.get("label", profile_name),
        "passed": err_count == 0,
        "error_count": err_count,
        "warning_count": warn_count,
        "checks": checks,
    }


def list_delivery_profiles() -> dict[str, Any]:
    """Return all built-in podcast/broadcast delivery specification profiles."""
    return {"profile_count": len(DELIVERY_PROFILES), "profiles": DELIVERY_PROFILES}


def validate_delivery_profile(
    input_path: str,
    profile: str = "apple_podcasts",
    silence_threshold_dbfs: float = -50.0,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate a PCM WAV file against a target delivery specification profile."""
    if profile not in DELIVERY_PROFILES:
        raise ValueError(f"Unknown delivery profile: {profile}")
    spec = dict(DELIVERY_PROFILES[profile])
    if overrides:
        if not isinstance(overrides, dict):
            raise ValueError("overrides must be an object.")
        spec.update(overrides)
    stats = inspect_wav_header_and_stats(input_path, silence_threshold_dbfs=silence_threshold_dbfs)
    evaluation = _evaluate_stats_against_spec(stats, profile, spec)
    return {
        "stats": stats,
        **evaluation,
    }


def compare_wav_against_profiles(
    input_path: str,
    silence_threshold_dbfs: float = -50.0,
) -> dict[str, Any]:
    """Evaluate a WAV file against all built-in delivery specification profiles."""
    stats = inspect_wav_header_and_stats(input_path, silence_threshold_dbfs=silence_threshold_dbfs)
    reports = [_evaluate_stats_against_spec(stats, name, spec) for name, spec in DELIVERY_PROFILES.items()]
    passing = [r["profile"] for r in reports if r["passed"]]
    return {
        "stats": stats,
        "passing_profiles": passing,
        "all_passed": len(passing) == len(reports),
        "reports": reports,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "validate_delivery_profile":
        return validate_delivery_profile(**args)
    if name == "inspect_wav_header_and_stats":
        return inspect_wav_header_and_stats(**args)
    if name == "compare_wav_against_profiles":
        return compare_wav_against_profiles(**args)
    if name == "list_delivery_profiles":
        return list_delivery_profiles()
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Broadcast Delivery Audio Spec Validator CLI")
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
