#!/usr/bin/env python3
"""SuperAI Voice Input — Clean-room pure-stdlib audio inspection, VAD chunking & ASR adapter."""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-voice-input"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_wav_audio",
        "description": "Inspect WAV metadata (channels, sample rate, duration, peak/RMS dBFS) without external libraries.",
        "inputSchema": {
            "type": "object",
            "properties": {"wav_path": {"type": "string"}},
            "required": ["wav_path"],
        },
    },
    {
        "name": "detect_speech_segments",
        "description": "Energy-based VAD speech segment detector returning timestamped speech windows from a WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "wav_path": {"type": "string"},
                "frame_ms": {"type": "integer"},
                "rms_threshold": {"type": "integer"},
                "min_speech_ms": {"type": "integer"},
            },
            "required": ["wav_path"],
        },
    },
    {
        "name": "build_asr_request",
        "description": "Build a SenseVoice/Whisper-compatible local or cloud ASR multipart request plan (zero network side effects).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio_filename": {"type": "string"},
                "engine": {"type": "string"},
                "language": {"type": "string"},
                "endpoint_url": {"type": "string"},
            },
            "required": ["audio_filename"],
        },
    },
    {
        "name": "format_captions",
        "description": "Convert timestamped ASR segments into clean SRT, WebVTT, or normalized plain text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segments": {"type": "array"},
                "output_format": {"type": "string"},
            },
            "required": ["segments"],
        },
    },
]


def _rms_16bit(pcm: bytes) -> float:
    count = len(pcm) // 2
    if count <= 0:
        return 0.0
    samples = struct.unpack(f"<{count}h", pcm[: count * 2])
    mean_sq = sum(s * s for s in samples) / count
    return math.sqrt(mean_sq)


def inspect_wav_audio(wav_path: str) -> dict[str, Any]:
    path = Path(wav_path)
    if not path.is_file():
        return {"ok": False, "error": f"WAV file not found: {path.name}"}
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(min(nframes, sr * 60))
    duration_sec = round(nframes / sr, 3) if sr > 0 else 0.0
    rms = _rms_16bit(raw) if sw == 2 else 0.0
    dbfs = round(20.0 * math.log10(rms / 32768.0), 2) if rms > 0 else -96.0
    return {
        "ok": True,
        "file": path.name,
        "channels": ch,
        "sample_width_bytes": sw,
        "sample_rate_hz": sr,
        "frames": nframes,
        "duration_sec": duration_sec,
        "rms": round(rms, 2),
        "dbfs": dbfs,
        "asr_ready_16k_mono": (ch == 1 and sr == 16000 and sw == 2),
    }


def detect_speech_segments(
    wav_path: str,
    frame_ms: int = 30,
    rms_threshold: int = 450,
    min_speech_ms: int = 120,
) -> dict[str, Any]:
    path = Path(wav_path)
    if not path.is_file():
        return {"ok": False, "error": f"WAV file not found: {path.name}"}
    frame_ms = max(10, min(200, int(frame_ms)))
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        if sw != 2:
            return {"ok": False, "error": "Only 16-bit PCM WAV is supported by stdlib VAD."}
        frames_per_win = max(1, int(sr * frame_ms / 1000))
        segments: list[dict[str, Any]] = []
        in_speech = False
        start_ms = 0
        idx = 0
        while True:
            chunk = wf.readframes(frames_per_win)
            if not chunk:
                break
            t_ms = idx * frame_ms
            rms = _rms_16bit(chunk)
            if rms >= rms_threshold and not in_speech:
                in_speech = True
                start_ms = t_ms
            elif rms < rms_threshold and in_speech:
                in_speech = False
                if t_ms - start_ms >= min_speech_ms:
                    segments.append({"start_ms": start_ms, "end_ms": t_ms, "duration_ms": t_ms - start_ms})
            idx += 1
        end_ms = idx * frame_ms
        if in_speech and end_ms - start_ms >= min_speech_ms:
            segments.append({"start_ms": start_ms, "end_ms": end_ms, "duration_ms": end_ms - start_ms})
    return {
        "ok": True,
        "channels": ch,
        "sample_rate_hz": sr,
        "segment_count": len(segments),
        "segments": segments,
    }


def build_asr_request(
    audio_filename: str,
    engine: str = "sensevoice-small",
    language: str = "auto",
    endpoint_url: str = "https://api.example.invalid/v1/audio/transcriptions",
) -> dict[str, Any]:
    clean_name = Path(audio_filename).name
    supported = {"sensevoice-small", "whisper-large-v3-turbo", "paraformer-zh"}
    chosen = engine if engine in supported else "sensevoice-small"
    return {
        "ok": True,
        "engine": chosen,
        "endpoint_url": endpoint_url,
        "method": "POST",
        "headers": {"Authorization": "Bearer ${SUPERAI_ASR_API_KEY}"},
        "form_fields": {
            "model": chosen,
            "language": language,
            "response_format": "verbose_json",
            "file": clean_name,
        },
        "offline_fallback": chosen == "sensevoice-small",
    }


def _fmt_ts(sec: float, sep: str) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h, rem = divmod(ms_total, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def format_captions(segments: list[dict[str, Any]], output_format: str = "srt") -> dict[str, Any]:
    fmt = output_format.lower().strip()
    if fmt not in {"srt", "vtt", "text"}:
        return {"ok": False, "error": f"Unsupported output_format: {output_format}"}
    cleaned = []
    for seg in segments:
        txt = re.sub(r"\s+", " ", str(seg.get("text", "")).strip())
        if not txt:
            continue
        cleaned.append((float(seg.get("start", 0.0)), float(seg.get("end", 0.0)), txt))
    if fmt == "text":
        return {"ok": True, "format": "text", "content": " ".join(c[2] for c in cleaned), "cue_count": len(cleaned)}
    lines: list[str] = ["WEBVTT", ""] if fmt == "vtt" else []
    sep = "." if fmt == "vtt" else ","
    for i, (st, ed, txt) in enumerate(cleaned, 1):
        if fmt == "srt":
            lines.append(str(i))
        lines.append(f"{_fmt_ts(st, sep)} --> {_fmt_ts(ed, sep)}")
        lines.append(txt)
        lines.append("")
    return {"ok": True, "format": fmt, "content": "\n".join(lines).strip() + "\n", "cue_count": len(cleaned)}


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "inspect_wav_audio": inspect_wav_audio,
        "detect_speech_segments": detect_speech_segments,
        "build_asr_request": build_asr_request,
        "format_captions": format_captions,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Voice Input Clean-Room CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str, default=None)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        if not isinstance(payload, dict):
            print(json.dumps({"ok": False, "error": "Arguments must be a JSON object"}))
            return 2
        res = handle_tool(ns.tool, payload)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
