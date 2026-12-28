#!/usr/bin/env python3
"""SuperAI Voice TTS — Clean-room pure-stdlib text chunker, voice preset router & offline WAV synthesizer."""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-voice-tts"

VOICE_PRESETS: dict[str, dict[str, Any]] = {
    "zh-cn-studio-female": {"lang": "zh-CN", "style": "warm-clear", "rate": 1.0, "pitch_hz": 240.0},
    "zh-cn-news-male": {"lang": "zh-CN", "style": "broadcast", "rate": 1.0, "pitch_hz": 145.0},
    "en-us-calm-narrator": {"lang": "en-US", "style": "narration", "rate": 1.0, "pitch_hz": 185.0},
    "en-us-crisp-assistant": {"lang": "en-US", "style": "assistant", "rate": 1.05, "pitch_hz": 220.0},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "chunk_speech_text",
        "description": "Split long bilingual text cleanly on sentence boundaries for low-latency streaming TTS.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "max_chars": {"type": "integer"}},
            "required": ["text"],
        },
    },
    {
        "name": "build_tts_payload",
        "description": "Build a clean OpenAI-compatible or local bridge TTS synthesis request payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "voice_id": {"type": "string"},
                "speed": {"type": "number"},
                "response_format": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "synthesize_preview_wav",
        "description": "Generate a deterministic offline WAV audio marker/chime file for local pipeline testing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "duration_sec": {"type": "number"},
                "frequency_hz": {"type": "number"},
                "sample_rate": {"type": "integer"},
            },
            "required": ["output_path"],
        },
    },
    {
        "name": "list_voice_presets",
        "description": "List built-in multilingual voice presets and speaking parameters.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def chunk_speech_text(text: str, max_chars: int = 180) -> dict[str, Any]:
    clean = re.sub(r"\s+", " ", text.strip())
    if not clean:
        return {"ok": True, "chunk_count": 0, "chunks": []}
    limit = max(30, min(1000, int(max_chars)))
    sentences = [s.strip() for s in re.split(r"(?<=[。！？.!?；;])\s*", clean) if s.strip()]
    chunks: list[str] = []
    buf = ""
    for sent in sentences:
        if len(sent) > limit:
            if buf:
                chunks.append(buf)
                buf = ""
            for i in range(0, len(sent), limit):
                chunks.append(sent[i : i + limit])
        elif not buf:
            buf = sent
        elif len(buf) + 1 + len(sent) <= limit:
            buf = f"{buf} {sent}"
        else:
            chunks.append(buf)
            buf = sent
    if buf:
        chunks.append(buf)
    est_sec = round(sum(len(c) for c in chunks) / 14.0, 2)
    return {"ok": True, "chunk_count": len(chunks), "estimated_duration_sec": est_sec, "chunks": chunks}


def build_tts_payload(
    text: str,
    voice_id: str = "zh-cn-studio-female",
    speed: float = 1.0,
    response_format: str = "wav",
) -> dict[str, Any]:
    preset = VOICE_PRESETS.get(voice_id, VOICE_PRESETS["zh-cn-studio-female"])
    clamped_speed = round(max(0.5, min(2.0, float(speed))), 2)
    fmt = response_format.lower() if response_format.lower() in {"wav", "mp3", "opus", "pcm"} else "wav"
    chunked = chunk_speech_text(text)
    return {
        "ok": True,
        "voice_id": voice_id if voice_id in VOICE_PRESETS else "zh-cn-studio-female",
        "preset": preset,
        "speed": clamped_speed,
        "response_format": fmt,
        "requests": [
            {"chunk_index": idx, "input": chunk, "voice": voice_id, "speed": clamped_speed, "response_format": fmt}
            for idx, chunk in enumerate(chunked["chunks"])
        ],
    }


def synthesize_preview_wav(
    output_path: str,
    duration_sec: float = 0.4,
    frequency_hz: float = 440.0,
    sample_rate: int = 16000,
) -> dict[str, Any]:
    dur = max(0.05, min(5.0, float(duration_sec)))
    freq = max(80.0, min(4000.0, float(frequency_hz)))
    sr = max(8000, min(48000, int(sample_rate)))
    total_samples = int(sr * dur)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray()
    for i in range(total_samples):
        env = min(1.0, i / 120.0, (total_samples - i) / 120.0)
        val = int(12000 * env * math.sin(2.0 * math.pi * freq * i / sr))
        pcm.extend(struct.pack("<h", val))
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(pcm))
    return {"ok": True, "output_file": out.name, "bytes": out.stat().st_size, "duration_sec": dur, "sample_rate": sr}


def list_voice_presets() -> dict[str, Any]:
    return {"ok": True, "count": len(VOICE_PRESETS), "presets": VOICE_PRESETS}


def handle_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = dict(arguments or {})
    dispatch = {
        "chunk_speech_text": chunk_speech_text,
        "build_tts_payload": build_tts_payload,
        "synthesize_preview_wav": synthesize_preview_wav,
        "list_voice_presets": list_voice_presets,
    }
    fn = dispatch.get(name)
    if fn is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except TypeError as exc:
        return {"ok": False, "error": f"Invalid arguments: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Voice TTS Clean-Room CLI")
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
