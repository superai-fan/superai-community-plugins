"""Pure-Python WAV Bit-Depth Converter & TPDF Dither using only stdlib."""

from __future__ import annotations

import argparse
import json
import math
import random
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-wav-dither-bit"

SUPPORTED_BITS = (8, 16, 24)
DITHER_MODES = ("tpdf", "rpdf", "none")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_wav_bit_depth",
        "description": "Convert PCM WAV bit depth (8, 16, or 24-bit) with TPDF/RPDF/none dithering and peak headroom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "target_bits": {"type": "integer", "enum": list(SUPPORTED_BITS), "default": 16},
                "dither": {"type": "string", "enum": list(DITHER_MODES), "default": "tpdf"},
                "seed": {"type": "integer", "default": 2026},
                "headroom_dbfs": {"type": "number", "default": -0.3},
            },
            "required": ["input_path", "output_path"],
        },
    },
    {
        "name": "measure_quantization_snr",
        "description": "Measure theoretical and empirical quantization SNR and noise-floor dBFS for a target bit depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "target_bits": {"type": "integer", "enum": list(SUPPORTED_BITS), "default": 16},
                "dither": {"type": "string", "enum": list(DITHER_MODES), "default": "tpdf"},
                "seed": {"type": "integer", "default": 2026},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "compare_dither_modes",
        "description": "Compare none, rpdf, and tpdf quantization error metrics on a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "target_bits": {"type": "integer", "enum": list(SUPPORTED_BITS), "default": 8},
                "seed": {"type": "integer", "default": 2026},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "analyze_wav_bit_stats",
        "description": "Inspect WAV bit depth, peak headroom, RMS level, and theoretical dynamic range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
]


def _lin_to_db(val: float) -> float:
    if val <= 0.0:
        return -120.0
    return max(-120.0, 20.0 * math.log10(val))


def _read_wav(path: str | Path) -> tuple[list[list[float]], int, int]:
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
    elif width == 3:
        vals = []
        for idx in range(0, len(raw), 3):
            v = raw[idx] | (raw[idx + 1] << 8) | (raw[idx + 2] << 16)
            if v & 0x800000:
                v -= 0x1000000
            vals.append(v / 8388608.0)
    elif width == 4:
        vals = [s / 2147483648.0 for s in struct.unpack(f"<{len(raw) // 4}i", raw)]
    else:
        raise ValueError(f"Unsupported sample width: {width}")

    per_ch = [vals[c::ch] for c in range(ch)]
    if not per_ch or not per_ch[0]:
        raise ValueError("WAV file contains no audio samples.")
    return per_ch, sr, width * 8


def _quantize_samples(
    channels: list[list[float]],
    target_bits: int,
    dither: str,
    seed: int,
) -> tuple[list[list[float]], list[list[int]], float]:
    if target_bits not in SUPPORTED_BITS:
        raise ValueError(f"Unsupported target_bits: {target_bits}. Expected one of {SUPPORTED_BITS}.")
    if dither not in DITHER_MODES:
        raise ValueError(f"Unsupported dither mode: {dither}. Expected one of {DITHER_MODES}.")

    rng = random.Random(int(seed))
    max_pos = (1 << (target_bits - 1)) - 1
    min_neg = -(1 << (target_bits - 1))
    lsb = 1.0 / (1 << (target_bits - 1))

    q_floats: list[list[float]] = []
    q_ints: list[list[int]] = []
    err_sq_sum = 0.0
    total_samples = 0

    for ch in channels:
        f_buf: list[float] = []
        i_buf: list[int] = []
        for s in ch:
            if dither == "tpdf":
                noise = (rng.random() - rng.random()) * lsb
            elif dither == "rpdf":
                noise = (rng.random() - 0.5) * lsb
            else:
                noise = 0.0
            dithered = max(-1.0, min(1.0, s + noise))
            if target_bits == 8:
                raw_int = int(round(dithered * max_pos))
                clamped = max(min_neg, min(max_pos, raw_int))
                i_buf.append(clamped + 128)
                recon = clamped / 128.0
            else:
                raw_int = int(round(dithered * max_pos))
                clamped = max(min_neg, min(max_pos, raw_int))
                i_buf.append(clamped)
                recon = clamped / float(1 << (target_bits - 1))
            f_buf.append(recon)
            err = recon - s
            err_sq_sum += err * err
            total_samples += 1
        q_floats.append(f_buf)
        q_ints.append(i_buf)

    err_rms = math.sqrt(err_sq_sum / max(1, total_samples))
    return q_floats, q_ints, err_rms


def _pack_pcm(q_ints: list[list[int]], target_bits: int) -> bytes:
    n_ch = len(q_ints)
    n_frames = len(q_ints[0])
    if target_bits == 8:
        inter = [q_ints[c][i] for i in range(n_frames) for c in range(n_ch)]
        return struct.pack(f"<{len(inter)}B", *inter)
    if target_bits == 16:
        inter = [q_ints[c][i] for i in range(n_frames) for c in range(n_ch)]
        return struct.pack(f"<{len(inter)}h", *inter)
    buf = bytearray()
    for i in range(n_frames):
        for c in range(n_ch):
            v = q_ints[c][i]
            if v < 0:
                v += 0x1000000
            buf.append(v & 0xFF)
            buf.append((v >> 8) & 0xFF)
            buf.append((v >> 16) & 0xFF)
    return bytes(buf)


def convert_wav_bit_depth(
    input_path: str | Path,
    output_path: str | Path,
    target_bits: int = 16,
    dither: str = "tpdf",
    seed: int = 2026,
    headroom_dbfs: float = -0.3,
) -> dict[str, Any]:
    """Convert a PCM WAV file to 8, 16, or 24-bit depth with optional dithering."""
    channels, sr, src_bits = _read_wav(input_path)
    ceil_lin = min(0.9999, math.pow(10.0, headroom_dbfs / 20.0))
    peak = max((abs(s) for ch in channels for s in ch), default=0.0)
    scaled = False
    if peak > ceil_lin and peak > 0.0:
        gain = ceil_lin / peak
        channels = [[s * gain for s in ch] for ch in channels]
        scaled = True

    q_floats, q_ints, err_rms = _quantize_samples(channels, int(target_bits), dither, seed)
    packed = _pack_pcm(q_ints, int(target_bits))
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(len(q_ints))
        wf.setsampwidth(int(target_bits) // 8)
        wf.setframerate(sr)
        wf.writeframes(packed)

    out_peak = max((abs(s) for ch in q_floats for s in ch), default=0.0)
    return {
        "output_path": str(out_path),
        "sample_rate": sr,
        "channels": len(q_ints),
        "frames": len(q_ints[0]),
        "source_bits": src_bits,
        "target_bits": int(target_bits),
        "dither": dither,
        "peak_scaled_for_headroom": scaled,
        "output_peak_dbfs": round(_lin_to_db(out_peak), 2),
        "noise_floor_rms_dbfs": round(_lin_to_db(err_rms), 2),
    }


def measure_quantization_snr(
    input_path: str | Path,
    target_bits: int = 16,
    dither: str = "tpdf",
    seed: int = 2026,
) -> dict[str, Any]:
    """Compute theoretical and empirical quantization SNR for a target bit depth."""
    channels, sr, src_bits = _read_wav(input_path)
    flat = [s for ch in channels for s in ch]
    sig_rms = math.sqrt(sum(s * s for s in flat) / len(flat))
    _, _, err_rms = _quantize_samples(channels, int(target_bits), dither, seed)
    emp_snr = (_lin_to_db(sig_rms) - _lin_to_db(err_rms)) if sig_rms > 0 else 0.0
    theo_snr = 6.0206 * int(target_bits) + 1.7609
    return {
        "source_bits": src_bits,
        "target_bits": int(target_bits),
        "dither": dither,
        "signal_rms_dbfs": round(_lin_to_db(sig_rms), 2),
        "noise_rms_dbfs": round(_lin_to_db(err_rms), 2),
        "empirical_snr_db": round(emp_snr, 2),
        "theoretical_max_snr_db": round(theo_snr, 2),
    }


def compare_dither_modes(
    input_path: str | Path,
    target_bits: int = 8,
    seed: int = 2026,
) -> dict[str, Any]:
    """Compare none, rpdf, and tpdf quantization metrics side-by-side."""
    channels, _, src_bits = _read_wav(input_path)
    results: dict[str, dict[str, Any]] = {}
    for mode in DITHER_MODES:
        q_floats, _, err_rms = _quantize_samples(channels, int(target_bits), mode, seed)
        max_err = max(
            abs(qf - s)
            for ch_q, ch_s in zip(q_floats, channels)
            for qf, s in zip(ch_q, ch_s)
        )
        results[mode] = {
            "error_rms_dbfs": round(_lin_to_db(err_rms), 2),
            "max_abs_error": round(max_err, 6),
        }
    return {
        "source_bits": src_bits,
        "target_bits": int(target_bits),
        "modes": results,
    }


def analyze_wav_bit_stats(input_path: str | Path) -> dict[str, Any]:
    """Inspect WAV bit depth, dynamic headroom, and theoretical dynamic range."""
    channels, sr, src_bits = _read_wav(input_path)
    flat = [s for ch in channels for s in ch]
    peak = max(abs(s) for s in flat)
    rms = math.sqrt(sum(s * s for s in flat) / len(flat))
    return {
        "input_path": str(input_path),
        "sample_rate": sr,
        "channels": len(channels),
        "frames": len(channels[0]),
        "bit_depth": src_bits,
        "peak_dbfs": round(_lin_to_db(peak), 2),
        "headroom_db": round(max(0.0, -_lin_to_db(peak)), 2),
        "rms_dbfs": round(_lin_to_db(rms), 2),
        "theoretical_dynamic_range_db": round(6.0206 * src_bits + 1.7609, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for wav-dither-bit."""
    args = arguments or {}
    if name == "convert_wav_bit_depth":
        return convert_wav_bit_depth(**args)
    if name == "measure_quantization_snr":
        return measure_quantization_snr(**args)
    if name == "compare_dither_modes":
        return compare_dither_modes(**args)
    if name == "analyze_wav_bit_stats":
        return analyze_wav_bit_stats(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Bit-Depth & TPDF Dither CLI")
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
