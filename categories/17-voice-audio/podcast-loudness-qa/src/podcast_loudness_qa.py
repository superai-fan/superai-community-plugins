"""Pure-Python WAV K-weighted LUFS & Dynamic Range QA Estimator."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-podcast-loudness-qa"

LOUDNESS_PRESETS = {
    "podcast_mono": {"target_lufs": -16.0, "tolerance_lu": 1.5, "max_true_peak_dbtp": -1.0},
    "podcast_stereo": {"target_lufs": -16.0, "tolerance_lu": 1.5, "max_true_peak_dbtp": -1.0},
    "streaming": {"target_lufs": -14.0, "tolerance_lu": 1.5, "max_true_peak_dbtp": -1.0},
    "broadcast_ebu": {"target_lufs": -23.0, "tolerance_lu": 1.0, "max_true_peak_dbtp": -1.0},
}

MIN_DB = -120.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_wav_loudness",
        "description": "Estimate K-weighted integrated/short-term/momentary LUFS proxy, true-peak headroom, and dynamic range QA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "target_lufs": {"type": "number", "default": -16.0},
                "tolerance_lu": {"type": "number", "default": 1.5},
                "max_true_peak_dbtp": {"type": "number", "default": -1.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "recommend_gain_adjustment",
        "description": "Compute safe gain shift (dB) to reach a podcast, streaming, or broadcast loudness target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "preset": {"type": "string", "enum": list(LOUDNESS_PRESETS.keys()), "default": "podcast_stereo"},
                "target_lufs": {"type": "number"},
                "max_true_peak_dbtp": {"type": "number", "default": -1.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "detect_silence_gaps",
        "description": "Detect leading, trailing, and internal silence gaps below a dBFS threshold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "threshold_dbfs": {"type": "number", "default": -45.0},
                "min_gap_ms": {"type": "number", "default": 400.0},
                "window_ms": {"type": "number", "default": 20.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "check_stereo_phase",
        "description": "Analyze stereo L/R balance, mid/side energy ratio, and phase correlation coefficient.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
]


def _lin_to_db(value: float) -> float:
    if value <= 0.0:
        return MIN_DB
    return max(MIN_DB, 20.0 * math.log10(value))


def _power_to_lufs(mean_sq: float) -> float:
    if mean_sq <= 0.0:
        return MIN_DB
    return max(MIN_DB, -0.691 + 10.0 * math.log10(mean_sq))


def _read_wav(path: str | Path) -> tuple[list[list[float]], int, int]:
    wav_path = Path(path)
    if not wav_path.exists():
        raise FileNotFoundError(f"WAV file not found: {wav_path}")
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        sample_rate = wf.getframerate()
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
        raise ValueError(f"Unsupported sample width: {width} bytes.")

    per_channel = [vals[ch::channels] for ch in range(channels)]
    if not per_channel or not per_channel[0]:
        raise ValueError("WAV file contains no audio samples.")
    return per_channel, sample_rate, width


def _k_weighting_biquads(sample_rate: int) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Compute ITU-R BS.1770 K-weighting shelf + RLB high-pass biquad coefficients."""
    # Stage 1: high-shelf filter (+4 dB around 1681.97 Hz)
    f0 = 1681.974450955533
    gain_db = 3.999843853973347
    q_s1 = 0.7071752369554196
    k = math.tan(math.pi * f0 / sample_rate)
    vh = math.pow(10.0, gain_db / 20.0)
    vb = math.pow(vh, 0.4996667741545416)
    a0 = 1.0 + k / q_s1 + k * k
    b0 = (vh + vb * k / q_s1 + k * k) / a0
    b1 = 2.0 * (k * k - vh) / a0
    b2 = (vh - vb * k / q_s1 + k * k) / a0
    a1 = 2.0 * (k * k - 1.0) / a0
    a2 = (1.0 - k / q_s1 + k * k) / a0
    stage1 = (b0, b1, b2, a1, a2)

    # Stage 2: RLB high-pass filter (38.135 Hz)
    f0_hp = 38.13547087602444
    q_hp = 0.5003270373238773
    kh = math.tan(math.pi * f0_hp / sample_rate)
    a0_h = 1.0 + kh / q_hp + kh * kh
    stage2 = (
        1.0 / a0_h,
        -2.0 / a0_h,
        1.0 / a0_h,
        2.0 * (kh * kh - 1.0) / a0_h,
        (1.0 - kh / q_hp + kh * kh) / a0_h,
    )
    return stage1, stage2


def _apply_biquad(samples: list[float], coeffs: tuple[float, ...]) -> list[float]:
    b0, b1, b2, a1, a2 = coeffs
    x1 = x2 = y1 = y2 = 0.0
    out: list[float] = []
    for x0 in samples:
        y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        out.append(y0)
        x2, x1 = x1, x0
        y2, y1 = y1, y0
    return out


def _estimate_true_peak(channel_data: list[list[float]]) -> float:
    """Estimate inter-sample true peak using 4x Catmull-Rom cubic interpolation."""
    peak = 0.0
    for ch in channel_data:
        n = len(ch)
        for i in range(n):
            val = abs(ch[i])
            if val > peak:
                peak = val
            if 1 <= i < n - 2:
                p0, p1, p2, p3 = ch[i - 1], ch[i], ch[i + 1], ch[i + 2]
                for frac in (0.25, 0.5, 0.75):
                    t = frac
                    t2 = t * t
                    t3 = t2 * t
                    interp = 0.5 * (
                        (2.0 * p1)
                        + (-p0 + p2) * t
                        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
                    )
                    if abs(interp) > peak:
                        peak = abs(interp)
    return peak


def _block_energies(weighted_channels: list[list[float]], block_len: int, hop_len: int) -> list[float]:
    num_frames = len(weighted_channels[0])
    if num_frames < block_len:
        mean_sq = sum(sum(s * s for s in ch) / max(1, num_frames) for ch in weighted_channels)
        return [mean_sq]
    energies: list[float] = []
    for start in range(0, num_frames - block_len + 1, hop_len):
        end = start + block_len
        block_sum = 0.0
        for ch in weighted_channels:
            block_sum += sum(s * s for s in ch[start:end]) / block_len
        energies.append(block_sum)
    return energies


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    low = int(math.floor(idx))
    high = min(len(ordered) - 1, low + 1)
    frac = idx - low
    return ordered[low] * (1.0 - frac) + ordered[high] * frac


def _measure_loudness_metrics(channel_data: list[list[float]], sample_rate: int) -> dict[str, Any]:
    s1, s2 = _k_weighting_biquads(sample_rate)
    weighted = [_apply_biquad(_apply_biquad(ch, s1), s2) for ch in channel_data]

    block_400 = max(1, int(round(sample_rate * 0.4)))
    hop_100 = max(1, int(round(sample_rate * 0.1)))
    momentary_e = _block_energies(weighted, block_400, hop_100)
    momentary_lufs = [_power_to_lufs(e) for e in momentary_e]

    # Absolute gate (-70 LUFS) then relative gate (-10 LU below ungated average).
    abs_gated = [e for e, lv in zip(momentary_e, momentary_lufs) if lv > -70.0]
    if abs_gated:
        ungated_lufs = _power_to_lufs(sum(abs_gated) / len(abs_gated))
        rel_gate = ungated_lufs - 10.0
        rel_gated = [e for e, lv in zip(momentary_e, momentary_lufs) if lv > -70.0 and lv > rel_gate]
        integrated_lufs = _power_to_lufs(sum(rel_gated) / len(rel_gated)) if rel_gated else ungated_lufs
    else:
        integrated_lufs = MIN_DB

    block_3s = max(1, int(round(sample_rate * 3.0)))
    short_e = _block_energies(weighted, block_3s, hop_100)
    short_lufs = [_power_to_lufs(e) for e in short_e]
    gated_short = [lv for lv in short_lufs if lv > -70.0]
    lra_proxy = (
        max(0.0, _percentile(gated_short, 0.95) - _percentile(gated_short, 0.10))
        if len(gated_short) >= 2
        else 0.0
    )

    flat = [s for ch in channel_data for s in ch]
    sample_peak = max(abs(s) for s in flat)
    rms = math.sqrt(sum(s * s for s in flat) / len(flat))
    true_peak = _estimate_true_peak(channel_data)
    crest_db = max(0.0, _lin_to_db(sample_peak) - _lin_to_db(rms)) if rms > 0.0 else 0.0

    return {
        "integrated_lufs": round(integrated_lufs, 2),
        "short_term_max_lufs": round(max(short_lufs), 2) if short_lufs else MIN_DB,
        "momentary_max_lufs": round(max(momentary_lufs), 2) if momentary_lufs else MIN_DB,
        "loudness_range_lu": round(lra_proxy, 2),
        "sample_peak_dbfs": round(_lin_to_db(sample_peak), 2),
        "true_peak_dbtp": round(_lin_to_db(true_peak), 2),
        "rms_dbfs": round(_lin_to_db(rms), 2),
        "crest_factor_db": round(crest_db, 2),
    }


def audit_wav_loudness(
    input_path: str | Path,
    target_lufs: float = -16.0,
    tolerance_lu: float = 1.5,
    max_true_peak_dbtp: float = -1.0,
) -> dict[str, Any]:
    """Run LUFS proxy, true-peak headroom, and dynamic range QA checks on a WAV file."""
    channel_data, sample_rate, width = _read_wav(input_path)
    frames = len(channel_data[0])
    metrics = _measure_loudness_metrics(channel_data, sample_rate)

    issues: list[dict[str, str]] = []
    delta = metrics["integrated_lufs"] - target_lufs
    if metrics["integrated_lufs"] <= MIN_DB + 1.0:
        issues.append({"severity": "error", "code": "silent_audio", "detail": "Audio is near digital silence."})
    elif delta > tolerance_lu:
        issues.append({"severity": "warning", "code": "too_loud", "detail": f"+{round(delta, 2)} LU over target"})
    elif delta < -tolerance_lu:
        issues.append({"severity": "warning", "code": "too_quiet", "detail": f"{round(delta, 2)} LU under target"})

    if metrics["true_peak_dbtp"] > max_true_peak_dbtp:
        issues.append(
            {
                "severity": "error",
                "code": "true_peak_exceeded",
                "detail": f"{metrics['true_peak_dbtp']} dBTP > {max_true_peak_dbtp} dBTP",
            }
        )
    if metrics["crest_factor_db"] < 4.0 and metrics["integrated_lufs"] > -40.0:
        issues.append(
            {
                "severity": "warning",
                "code": "over_compressed",
                "detail": f"crest_factor={metrics['crest_factor_db']} dB",
            }
        )

    return {
        "input_path": str(input_path),
        "sample_rate": sample_rate,
        "channels": len(channel_data),
        "bit_depth": width * 8,
        "duration_sec": round(frames / sample_rate, 3),
        "target_lufs": float(target_lufs),
        "delta_lu": round(delta, 2),
        "metrics": metrics,
        "passed": not any(i["severity"] == "error" for i in issues),
        "issues": issues,
    }


def recommend_gain_adjustment(
    input_path: str | Path,
    preset: str = "podcast_stereo",
    target_lufs: float | None = None,
    max_true_peak_dbtp: float = -1.0,
) -> dict[str, Any]:
    """Recommend safe linear/dB gain adjustment to reach a loudness target."""
    if preset not in LOUDNESS_PRESETS:
        raise ValueError(f"Unknown preset: {preset}. Expected one of {list(LOUDNESS_PRESETS.keys())}.")
    cfg = LOUDNESS_PRESETS[preset]
    goal = float(target_lufs) if target_lufs is not None else float(cfg["target_lufs"])
    channel_data, sample_rate, _ = _read_wav(input_path)
    metrics = _measure_loudness_metrics(channel_data, sample_rate)

    if metrics["integrated_lufs"] <= MIN_DB + 1.0:
        return {
            "preset": preset,
            "target_lufs": goal,
            "current_lufs": metrics["integrated_lufs"],
            "recommended_gain_db": 0.0,
            "needs_limiter": False,
            "note": "Track is silent; no gain recommended.",
        }

    needed_db = goal - metrics["integrated_lufs"]
    headroom_db = max_true_peak_dbtp - metrics["true_peak_dbtp"]
    needs_limiter = needed_db > headroom_db
    safe_gain_db = min(needed_db, headroom_db) if needs_limiter else needed_db

    return {
        "preset": preset,
        "target_lufs": goal,
        "current_lufs": metrics["integrated_lufs"],
        "current_true_peak_dbtp": metrics["true_peak_dbtp"],
        "needed_gain_db": round(needed_db, 2),
        "available_headroom_db": round(headroom_db, 2),
        "recommended_safe_gain_db": round(safe_gain_db, 2),
        "recommended_gain_linear": round(math.pow(10.0, safe_gain_db / 20.0), 4),
        "needs_limiter": needs_limiter,
        "projected_lufs_without_limiter": round(metrics["integrated_lufs"] + safe_gain_db, 2),
    }


def detect_silence_gaps(
    input_path: str | Path,
    threshold_dbfs: float = -45.0,
    min_gap_ms: float = 400.0,
    window_ms: float = 20.0,
) -> dict[str, Any]:
    """Detect silence gaps whose RMS level stays below threshold_dbfs for at least min_gap_ms."""
    channel_data, sample_rate, _ = _read_wav(input_path)
    num_frames = len(channel_data[0])
    win_len = max(1, int(round(sample_rate * max(5.0, window_ms) / 1000.0)))
    thresh_lin = math.pow(10.0, threshold_dbfs / 20.0)
    min_gap_sec = max(0.0, min_gap_ms / 1000.0)

    gaps: list[dict[str, Any]] = []
    gap_start: int | None = None
    for start in range(0, num_frames, win_len):
        end = min(num_frames, start + win_len)
        count = max(1, (end - start) * len(channel_data))
        sq_sum = 0.0
        for ch in channel_data:
            sq_sum += sum(s * s for s in ch[start:end])
        rms = math.sqrt(sq_sum / count)
        if rms <= thresh_lin:
            if gap_start is None:
                gap_start = start
        elif gap_start is not None:
            dur = (start - gap_start) / sample_rate
            if dur >= min_gap_sec:
                gaps.append(
                    {
                        "start_sec": round(gap_start / sample_rate, 3),
                        "end_sec": round(start / sample_rate, 3),
                        "duration_sec": round(dur, 3),
                    }
                )
            gap_start = None
    if gap_start is not None:
        dur = (num_frames - gap_start) / sample_rate
        if dur >= min_gap_sec:
            gaps.append(
                {
                    "start_sec": round(gap_start / sample_rate, 3),
                    "end_sec": round(num_frames / sample_rate, 3),
                    "duration_sec": round(dur, 3),
                }
            )

    total_dur = num_frames / sample_rate
    silence_total = sum(g["duration_sec"] for g in gaps)
    return {
        "duration_sec": round(total_dur, 3),
        "threshold_dbfs": float(threshold_dbfs),
        "min_gap_ms": float(min_gap_ms),
        "gap_count": len(gaps),
        "total_silence_sec": round(silence_total, 3),
        "silence_ratio": round(silence_total / total_dur, 4) if total_dur > 0 else 0.0,
        "gaps": gaps,
    }


def check_stereo_phase(input_path: str | Path) -> dict[str, Any]:
    """Check stereo L/R balance, mid/side ratio, and phase correlation coefficient."""
    channel_data, sample_rate, _ = _read_wav(input_path)
    if len(channel_data) < 2:
        return {
            "channels": len(channel_data),
            "sample_rate": sample_rate,
            "is_stereo": False,
            "phase_correlation": 1.0,
            "lr_balance_db": 0.0,
            "status": "mono_source",
        }
    left, right = channel_data[0], channel_data[1]
    sum_l2 = sum(x * x for x in left)
    sum_r2 = sum(x * x for x in right)
    sum_lr = sum(x * y for x, y in zip(left, right))
    denom = math.sqrt(sum_l2 * sum_r2)
    corr = (sum_lr / denom) if denom > 0.0 else 0.0
    rms_l = math.sqrt(sum_l2 / len(left))
    rms_r = math.sqrt(sum_r2 / len(right))
    balance_db = _lin_to_db(rms_r) - _lin_to_db(rms_l) if (rms_l > 0 and rms_r > 0) else 0.0

    mid_e = sum(((a + b) * 0.5) ** 2 for a, b in zip(left, right))
    side_e = sum(((a - b) * 0.5) ** 2 for a, b in zip(left, right))
    ms_ratio_db = 10.0 * math.log10(mid_e / side_e) if (mid_e > 0 and side_e > 0) else 0.0

    if corr < -0.2:
        status = "phase_inverted_risk"
    elif corr < 0.2:
        status = "wide_stereo_warning"
    elif abs(balance_db) > 3.0:
        status = "imbalanced_lr"
    else:
        status = "healthy"

    return {
        "channels": len(channel_data),
        "sample_rate": sample_rate,
        "is_stereo": True,
        "rms_left_dbfs": round(_lin_to_db(rms_l), 2),
        "rms_right_dbfs": round(_lin_to_db(rms_r), 2),
        "lr_balance_db": round(balance_db, 2),
        "phase_correlation": round(corr, 4),
        "mid_side_ratio_db": round(ms_ratio_db, 2),
        "status": status,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-loudness-qa."""
    args = arguments or {}
    if name == "audit_wav_loudness":
        return audit_wav_loudness(**args)
    if name == "recommend_gain_adjustment":
        return recommend_gain_adjustment(**args)
    if name == "detect_silence_gaps":
        return detect_silence_gaps(**args)
    if name == "check_stereo_phase":
        return check_stereo_phase(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audio LUFS & Dynamic Range QA Estimator CLI")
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
