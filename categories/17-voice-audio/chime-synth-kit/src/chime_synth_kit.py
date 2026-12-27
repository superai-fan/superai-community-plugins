"""UI Notification Chime & Earcon WAV Forge using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

PLUGIN_ID = "superai-chime-synth-kit"

DEFAULT_ADSR = {"attack_ms": 6.0, "decay_ms": 40.0, "sustain": 0.45, "release_ms": 110.0}

EARCON_PRESETS: dict[str, dict[str, Any]] = {
    "success": {
        "description": "Bright ascending major-third confirmation chime.",
        "harmonics": [1.0, 0.25, 0.08],
        "notes": [
            {"freq_hz": 523.25, "start_ms": 0.0, "duration_ms": 130.0, "gain": 0.8},
            {"freq_hz": 659.25, "start_ms": 95.0, "duration_ms": 160.0, "gain": 0.9},
            {"freq_hz": 783.99, "start_ms": 190.0, "duration_ms": 260.0, "gain": 1.0},
        ],
    },
    "warning": {
        "description": "Two-pulse amber caution interval.",
        "harmonics": [1.0, 0.35],
        "notes": [
            {"freq_hz": 440.0, "start_ms": 0.0, "duration_ms": 120.0, "gain": 0.9},
            {"freq_hz": 415.3, "start_ms": 150.0, "duration_ms": 180.0, "gain": 0.9},
        ],
    },
    "error": {
        "description": "Low descending minor-second alert tone.",
        "harmonics": [1.0, 0.4, 0.15],
        "notes": [
            {"freq_hz": 329.63, "start_ms": 0.0, "duration_ms": 140.0, "gain": 0.9},
            {"freq_hz": 246.94, "start_ms": 130.0, "duration_ms": 260.0, "gain": 1.0},
        ],
    },
    "ping": {
        "description": "Minimal crisp single bell ping.",
        "harmonics": [1.0, 0.22, 0.1],
        "notes": [
            {"freq_hz": 880.0, "start_ms": 0.0, "duration_ms": 240.0, "gain": 1.0},
        ],
    },
    "boot": {
        "description": "Warm startup chord arpeggio.",
        "harmonics": [1.0, 0.28, 0.12],
        "notes": [
            {"freq_hz": 261.63, "start_ms": 0.0, "duration_ms": 420.0, "gain": 0.65},
            {"freq_hz": 329.63, "start_ms": 80.0, "duration_ms": 360.0, "gain": 0.72},
            {"freq_hz": 392.0, "start_ms": 160.0, "duration_ms": 320.0, "gain": 0.8},
            {"freq_hz": 523.25, "start_ms": 250.0, "duration_ms": 420.0, "gain": 0.95},
        ],
    },
    "complete": {
        "description": "Gentle perfect-fifth task completion bell.",
        "harmonics": [1.0, 0.18],
        "notes": [
            {"freq_hz": 587.33, "start_ms": 0.0, "duration_ms": 180.0, "gain": 0.8},
            {"freq_hz": 880.0, "start_ms": 120.0, "duration_ms": 320.0, "gain": 0.95},
        ],
    },
    "click": {
        "description": "Subtle percussive tactile UI click.",
        "harmonics": [1.0],
        "adsr": {"attack_ms": 1.0, "decay_ms": 18.0, "sustain": 0.1, "release_ms": 20.0},
        "notes": [
            {"freq_hz": 1200.0, "end_freq_hz": 420.0, "start_ms": 0.0, "duration_ms": 42.0, "gain": 0.9},
        ],
    },
    "notify": {
        "description": "Soft two-note message arrival chime.",
        "harmonics": [1.0, 0.2],
        "notes": [
            {"freq_hz": 659.25, "start_ms": 0.0, "duration_ms": 140.0, "gain": 0.85},
            {"freq_hz": 987.77, "start_ms": 110.0, "duration_ms": 260.0, "gain": 0.95},
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_earcon_presets",
        "description": "List available built-in UI earcon presets with note counts and descriptions.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "synthesize_earcon",
        "description": "Synthesize a named UI earcon preset to a peak-normalized 16-bit PCM WAV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(EARCON_PRESETS.keys())},
                "output_path": {"type": "string"},
                "sample_rate": {"type": "integer", "default": 44100},
                "target_peak_dbfs": {"type": "number", "default": -3.0},
                "pitch_shift_ratio": {"type": "number", "default": 1.0},
            },
            "required": ["preset", "output_path"],
        },
    },
    {
        "name": "synthesize_earcon_pack",
        "description": "Batch-synthesize multiple (or all) UI earcon presets into a directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_dir": {"type": "string"},
                "presets": {"type": "array", "items": {"type": "string"}},
                "sample_rate": {"type": "integer", "default": 44100},
                "target_peak_dbfs": {"type": "number", "default": -3.0},
            },
            "required": ["output_dir"],
        },
    },
    {
        "name": "synthesize_custom_chime",
        "description": "Compose a custom polyphonic chime WAV with ADSR envelope, harmonics, and optional pitch glide.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {"type": "string"},
                "notes": {"type": "array", "items": {"type": "object"}},
                "harmonics": {"type": "array", "items": {"type": "number"}},
                "adsr": {"type": "object"},
                "sample_rate": {"type": "integer", "default": 44100},
                "target_peak_dbfs": {"type": "number", "default": -3.0},
            },
            "required": ["output_path", "notes"],
        },
    },
]


def _adsr_gain(t_ms: float, dur_ms: float, adsr: dict[str, float]) -> float:
    att = max(0.5, float(adsr.get("attack_ms", 6.0)))
    dec = max(0.5, float(adsr.get("decay_ms", 40.0)))
    sus = max(0.0, min(1.0, float(adsr.get("sustain", 0.45))))
    rel = max(1.0, float(adsr.get("release_ms", 110.0)))

    if t_ms < 0.0 or t_ms > dur_ms:
        return 0.0
    if t_ms < att:
        env = t_ms / att
    elif t_ms < att + dec:
        env = 1.0 - (1.0 - sus) * ((t_ms - att) / dec)
    else:
        env = sus
    rem = dur_ms - t_ms
    if rem < rel:
        env *= max(0.0, rem / rel)
    return env


def _render_notes_to_wav(
    output_path: str | Path,
    notes: list[dict[str, Any]],
    harmonics: list[float],
    adsr: dict[str, float],
    sample_rate: int,
    target_peak_dbfs: float,
    pitch_shift_ratio: float = 1.0,
) -> dict[str, Any]:
    if not notes:
        raise ValueError("notes must be a non-empty list.")
    if sample_rate < 8000 or sample_rate > 96000:
        raise ValueError("sample_rate must be between 8000 and 96000.")
    if pitch_shift_ratio <= 0.0:
        raise ValueError("pitch_shift_ratio must be positive.")

    total_ms = max(float(n.get("start_ms", 0.0)) + float(n.get("duration_ms", 150.0)) for n in notes) + 25.0
    total_frames = max(1, int(round(sample_rate * total_ms / 1000.0)))
    mix = [0.0] * total_frames
    harm_weights = harmonics or [1.0]

    for note in notes:
        start_ms = max(0.0, float(note.get("start_ms", 0.0)))
        dur_ms = max(5.0, float(note.get("duration_ms", 150.0)))
        f_start = float(note["freq_hz"]) * pitch_shift_ratio
        f_end = float(note.get("end_freq_hz", note["freq_hz"])) * pitch_shift_ratio
        gain = float(note.get("gain", 1.0))
        s_idx = int(round(sample_rate * start_ms / 1000.0))
        count = max(1, int(round(sample_rate * dur_ms / 1000.0)))
        phase = 0.0
        for i in range(count):
            dst = s_idx + i
            if dst >= total_frames:
                break
            t_ms = i * 1000.0 / sample_rate
            ratio = i / max(1, count - 1)
            inst_f = f_start + (f_end - f_start) * ratio
            phase += 2.0 * math.pi * inst_f / sample_rate
            val = 0.0
            for h_idx, weight in enumerate(harm_weights, start=1):
                val += weight * math.sin(phase * h_idx)
            env = _adsr_gain(t_ms, dur_ms, adsr)
            mix[dst] += gain * env * val

    peak = max((abs(s) for s in mix), default=0.0)
    target_lin = min(0.9999, math.pow(10.0, target_peak_dbfs / 20.0))
    scale = (target_lin / peak) if peak > 0.0 else 1.0
    pcm = [int(round(max(-1.0, min(1.0, s * scale)) * 32767.0)) for s in mix]

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))

    final_peak = max((abs(v) for v in pcm), default=0) / 32767.0
    peak_db = round(20.0 * math.log10(final_peak), 2) if final_peak > 0 else -120.0
    return {
        "output_path": str(out_path),
        "sample_rate": sample_rate,
        "frames": total_frames,
        "duration_ms": round(total_frames * 1000.0 / sample_rate, 1),
        "peak_dbfs": peak_db,
        "note_count": len(notes),
    }


def list_earcon_presets() -> dict[str, Any]:
    """Return catalog of all built-in UI earcon presets."""
    items = []
    for name, spec in EARCON_PRESETS.items():
        dur_ms = max(n["start_ms"] + n["duration_ms"] for n in spec["notes"])
        items.append(
            {
                "preset": name,
                "description": spec["description"],
                "note_count": len(spec["notes"]),
                "approx_duration_ms": round(dur_ms, 1),
            }
        )
    return {"preset_count": len(items), "presets": items}


def synthesize_earcon(
    preset: str,
    output_path: str | Path,
    sample_rate: int = 44100,
    target_peak_dbfs: float = -3.0,
    pitch_shift_ratio: float = 1.0,
) -> dict[str, Any]:
    """Synthesize a named earcon preset into a WAV file."""
    key = preset.strip().lower()
    if key not in EARCON_PRESETS:
        raise ValueError(f"Unknown earcon preset: {preset}. Expected one of {list(EARCON_PRESETS.keys())}.")
    spec = EARCON_PRESETS[key]
    meta = _render_notes_to_wav(
        output_path=output_path,
        notes=spec["notes"],
        harmonics=spec.get("harmonics", [1.0]),
        adsr=spec.get("adsr", DEFAULT_ADSR),
        sample_rate=sample_rate,
        target_peak_dbfs=target_peak_dbfs,
        pitch_shift_ratio=pitch_shift_ratio,
    )
    meta["preset"] = key
    return meta


def synthesize_earcon_pack(
    output_dir: str | Path,
    presets: list[str] | None = None,
    sample_rate: int = 44100,
    target_peak_dbfs: float = -3.0,
) -> dict[str, Any]:
    """Batch-synthesize an earcon WAV pack into output_dir."""
    chosen = presets if presets else list(EARCON_PRESETS.keys())
    dest = Path(output_dir)
    dest.mkdir(parents=True, exist_ok=True)
    rendered: list[dict[str, Any]] = []
    for name in chosen:
        wav_path = dest / f"{name.strip().lower()}.wav"
        rendered.append(
            synthesize_earcon(
                preset=name,
                output_path=wav_path,
                sample_rate=sample_rate,
                target_peak_dbfs=target_peak_dbfs,
            )
        )
    return {
        "output_dir": str(dest),
        "file_count": len(rendered),
        "files": rendered,
    }


def synthesize_custom_chime(
    output_path: str | Path,
    notes: list[dict[str, Any]],
    harmonics: list[float] | None = None,
    adsr: dict[str, float] | None = None,
    sample_rate: int = 44100,
    target_peak_dbfs: float = -3.0,
) -> dict[str, Any]:
    """Synthesize a custom polyphonic chime WAV with ADSR and harmonics."""
    return _render_notes_to_wav(
        output_path=output_path,
        notes=notes,
        harmonics=harmonics if harmonics is not None else [1.0, 0.2],
        adsr=adsr if adsr is not None else DEFAULT_ADSR,
        sample_rate=sample_rate,
        target_peak_dbfs=target_peak_dbfs,
    )


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for chime-synth-kit."""
    args = arguments or {}
    if name == "list_earcon_presets":
        return list_earcon_presets()
    if name == "synthesize_earcon":
        return synthesize_earcon(**args)
    if name == "synthesize_earcon_pack":
        return synthesize_earcon_pack(**args)
    if name == "synthesize_custom_chime":
        return synthesize_custom_chime(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI Notification Chime & Earcon WAV Forge CLI")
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
