"""Pure-Python PCM WAV windowed RMS/peak dBFS envelope, anomaly detector, CSV export, and SVG bars."""

from __future__ import annotations

import argparse
import csv
from html import escape
import io
import json
import math
from pathlib import Path
import struct
import sys
from typing import Any
import wave

PLUGIN_ID = "superai-wav-rms-timeline"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_rms_timeline",
        "description": "Compute windowed RMS and peak dBFS loudness envelope over a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "window_ms": {"type": "number", "default": 100.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "export_envelope_csv",
        "description": "Export windowed WAV loudness envelope metrics as CSV text (optionally writing to output_path).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "window_ms": {"type": "number", "default": 100.0},
                "output_path": {"type": "string"},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "find_level_anomalies",
        "description": "Detect clipping bursts and quiet dropout windows across a PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "window_ms": {"type": "number", "default": 50.0},
                "clip_threshold_dbfs": {"type": "number", "default": -0.5},
                "dropout_threshold_dbfs": {"type": "number", "default": -55.0},
            },
            "required": ["input_path"],
        },
    },
    {
        "name": "render_waveform_svg",
        "description": "Render a standalone zero-CDN SVG waveform bar chart of peak and RMS levels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "window_ms": {"type": "number", "default": 50.0},
                "title": {"type": "string", "default": "WAV Loudness Envelope"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "width": {"type": "integer", "default": 760},
                "height": {"type": "integer", "default": 220},
            },
            "required": ["input_path"],
        },
    },
]


def _dbfs(linear: float) -> float:
    return -120.0 if linear <= 1e-12 else round(20.0 * math.log10(linear), 2)


def _read_wav_mono(path: str) -> tuple[int, int, int, list[float]]:
    with wave.open(path, "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sampwidth not in {1, 2, 3}:
        raise ValueError(f"Unsupported sample width: {sampwidth * 8}-bit (expected 8, 16, or 24-bit).")
    if channels < 1:
        raise ValueError("WAV file contains no audio channels.")
    mono: list[float] = []
    if sampwidth == 2:
        total = len(raw) // 2
        ints = struct.unpack(f"<{total}h", raw)
        for i in range(0, total, channels):
            mono.append(sum(ints[i + ch] for ch in range(channels)) / (channels * 32768.0))
    elif sampwidth == 1:
        for i in range(0, len(raw), channels):
            mono.append(sum((raw[i + ch] - 128) for ch in range(channels)) / (channels * 128.0))
    else:
        frame_bytes = 3 * channels
        frames = len(raw) // frame_bytes
        for f_idx in range(frames):
            base = f_idx * frame_bytes
            acc = 0.0
            for ch in range(channels):
                off = base + ch * 3
                val = raw[off] | (raw[off + 1] << 8) | (raw[off + 2] << 16)
                if val & 0x800000:
                    val -= 0x1000000
                acc += val / 8388608.0
            mono.append(acc / channels)
    return sample_rate, channels, sampwidth, mono


def compute_rms_timeline(input_path: str, window_ms: float = 100.0) -> dict[str, Any]:
    """Compute windowed RMS, peak dBFS, crest factor, and clipped samples."""
    w_ms = float(window_ms)
    if w_ms < 1.0:
        raise ValueError("window_ms must be >= 1.0.")
    sr, channels, sampwidth, mono = _read_wav_mono(input_path)
    win_frames = max(1, int(round(sr * w_ms / 1000.0)))
    n = len(mono)
    windows: list[dict[str, Any]] = []

    for idx, start in enumerate(range(0, n, win_frames), start=1):
        end = min(n, start + win_frames)
        chunk = mono[start:end]
        if not chunk:
            continue
        peak = max(abs(s) for s in chunk)
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk))
        clipped = sum(1 for s in chunk if abs(s) >= 0.995)
        peak_db = _dbfs(peak)
        rms_db = _dbfs(rms)
        crest = round(peak_db - rms_db, 2) if rms > 1e-12 else 0.0
        windows.append(
            {
                "window": idx,
                "start_sec": round(start / float(sr), 4),
                "end_sec": round(end / float(sr), 4),
                "rms_dbfs": rms_db,
                "peak_dbfs": peak_db,
                "crest_db": crest,
                "clipped_samples": clipped,
            }
        )

    max_peak = max((w["peak_dbfs"] for w in windows), default=-120.0)
    mean_rms = round(sum(w["rms_dbfs"] for w in windows) / len(windows), 2) if windows else -120.0
    return {
        "input_path": input_path,
        "sample_rate": sr,
        "channels": channels,
        "bit_depth": sampwidth * 8,
        "duration_sec": round(n / float(sr), 4) if sr else 0.0,
        "window_ms": w_ms,
        "window_count": len(windows),
        "max_peak_dbfs": max_peak,
        "mean_rms_dbfs": mean_rms,
        "windows": windows,
    }


def export_envelope_csv(
    input_path: str,
    window_ms: float = 100.0,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Export windowed RMS/peak loudness metrics as RFC 4180 CSV."""
    timeline = compute_rms_timeline(input_path, window_ms=window_ms)
    buf = io.StringIO()
    fields = ["window", "start_sec", "end_sec", "rms_dbfs", "peak_dbfs", "crest_db", "clipped_samples"]
    writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in timeline["windows"]:
        writer.writerow(row)
    csv_text = buf.getvalue()
    if output_path:
        Path(output_path).write_text(csv_text, encoding="utf-8")
    return {
        "input_path": input_path,
        "output_path": output_path or "",
        "row_count": timeline["window_count"],
        "csv": csv_text,
    }


def find_level_anomalies(
    input_path: str,
    window_ms: float = 50.0,
    clip_threshold_dbfs: float = -0.5,
    dropout_threshold_dbfs: float = -55.0,
) -> dict[str, Any]:
    """Flag clipping bursts and quiet dropout windows."""
    timeline = compute_rms_timeline(input_path, window_ms=window_ms)
    clips: list[dict[str, Any]] = []
    dropouts: list[dict[str, Any]] = []
    for w in timeline["windows"]:
        if w["peak_dbfs"] >= float(clip_threshold_dbfs) or w["clipped_samples"] > 0:
            clips.append(w)
        if w["rms_dbfs"] <= float(dropout_threshold_dbfs):
            dropouts.append(w)
    return {
        "input_path": input_path,
        "window_count": timeline["window_count"],
        "clipping_window_count": len(clips),
        "dropout_window_count": len(dropouts),
        "clipping_windows": clips,
        "dropout_windows": dropouts,
    }


def render_waveform_svg(
    input_path: str,
    window_ms: float = 50.0,
    title: str = "WAV Loudness Envelope",
    theme: str = "light",
    width: int = 760,
    height: int = 220,
) -> dict[str, Any]:
    """Render standalone zero-CDN SVG waveform peak/RMS bars."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    timeline = compute_rms_timeline(input_path, window_ms=window_ms)
    dark = theme == "dark"
    bg = "#0f172a" if dark else "#ffffff"
    fg = "#f8fafc" if dark else "#0f172a"
    muted = "#94a3b8" if dark else "#64748b"
    peak_col = "#38bdf8" if dark else "#93c5fd"
    rms_col = "#0ea5e9" if dark else "#0284c7"
    clip_col = "#f87171" if dark else "#dc2626"

    w = max(320, int(width))
    h = max(140, int(height))
    pad_l, pad_r, pad_t, pad_b = 28, 24, 44, 24
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    mid_y = pad_t + plot_h * 0.5
    wins = timeline["windows"]
    n = max(1, len(wins))
    step = plot_w / float(n)
    bar_w = max(1.0, step * 0.72)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">',
        f'  <rect width="{w}" height="{h}" rx="12" fill="{bg}" />',
        f'  <text x="{pad_l}" y="26" fill="{fg}" font-family="system-ui, sans-serif" font-size="15" font-weight="600">{escape(title)}</text>',
        f'  <text x="{w - pad_r}" y="26" text-anchor="end" fill="{muted}" font-family="system-ui, sans-serif" font-size="11">Peak {timeline["max_peak_dbfs"]} dBFS | Mean RMS {timeline["mean_rms_dbfs"]} dBFS</text>',
        f'  <line x1="{pad_l}" y1="{mid_y:.1f}" x2="{w - pad_r}" y2="{mid_y:.1f}" stroke="{muted}" stroke-opacity="0.35" stroke-width="1" />',
    ]

    for i, win in enumerate(wins):
        cx = pad_l + i * step + (step - bar_w) * 0.5
        peak_lin = 0.0 if win["peak_dbfs"] <= -100.0 else min(1.0, 10.0 ** (win["peak_dbfs"] / 20.0))
        rms_lin = 0.0 if win["rms_dbfs"] <= -100.0 else min(1.0, 10.0 ** (win["rms_dbfs"] / 20.0))
        ph = max(2.0, peak_lin * plot_h * 0.92)
        rh = max(1.5, rms_lin * plot_h * 0.92)
        p_color = clip_col if win["peak_dbfs"] >= -0.5 or win["clipped_samples"] > 0 else peak_col
        parts.append(
            f'  <rect x="{cx:.1f}" y="{mid_y - ph * 0.5:.1f}" width="{bar_w:.1f}" height="{ph:.1f}" rx="1" fill="{p_color}" opacity="0.55" />'
        )
        parts.append(
            f'  <rect x="{cx:.1f}" y="{mid_y - rh * 0.5:.1f}" width="{bar_w:.1f}" height="{rh:.1f}" rx="1" fill="{rms_col}" />'
        )

    parts.append("</svg>")
    return {
        "window_count": timeline["window_count"],
        "max_peak_dbfs": timeline["max_peak_dbfs"],
        "svg": "\n".join(parts) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "compute_rms_timeline":
        return compute_rms_timeline(**args)
    if name == "export_envelope_csv":
        return export_envelope_csv(**args)
    if name == "find_level_anomalies":
        return find_level_anomalies(**args)
    if name == "render_waveform_svg":
        return render_waveform_svg(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pure-Python WAV Loudness Envelope & CSV CLI")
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
