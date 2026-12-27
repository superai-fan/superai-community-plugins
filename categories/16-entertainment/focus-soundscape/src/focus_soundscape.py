"""Pure-Python ambient noise & focus soundscape synthesizer (stdlib wave/struct/math)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
from pathlib import Path
import random
import struct
from typing import Any
import wave

PLUGIN_ID = "superai-focus-soundscape"

CHORD_BANKS: dict[str, list[float]] = {
    "calm_major": [130.81, 196.00, 246.94, 329.63],   # C3 G3 B3 E4 (Cmaj7 open)
    "warm_minor": [110.00, 164.81, 196.00, 261.63],   # A2 E3 G3 C4 (Am7 open)
    "zen_fifth": [146.83, 220.00, 293.66],            # D3 A3 D4
    "night_pad": [98.00, 146.83, 196.00, 233.08],     # G2 D3 G3 Bb3
}

PRESETS: dict[str, dict[str, Any]] = {
    "deep-focus": {
        "description": "Balanced brown noise with gentle warm minor drone for deep work.",
        "noise_layers": {"white": 0.05, "pink": 0.25, "brown": 0.55},
        "chord": "warm_minor",
        "drone_level": 0.18,
        "breath_hz": 0.10,
        "fade_sec": 0.3,
    },
    "rain-cafe": {
        "description": "Airy pink noise rainfall texture with subtle bright sheen.",
        "noise_layers": {"white": 0.15, "pink": 0.65, "brown": 0.20},
        "chord": "calm_major",
        "drone_level": 0.08,
        "breath_hz": 0.08,
        "fade_sec": 0.25,
    },
    "night-coding": {
        "description": "Low rumble brown noise blended with nocturnal fifths pad.",
        "noise_layers": {"white": 0.02, "pink": 0.18, "brown": 0.68},
        "chord": "night_pad",
        "drone_level": 0.22,
        "breath_hz": 0.06,
        "fade_sec": 0.4,
    },
    "zen-garden": {
        "description": "Soft pink breeze over tranquil open fifth harmonic drone.",
        "noise_layers": {"white": 0.04, "pink": 0.45, "brown": 0.20},
        "chord": "zen_fifth",
        "drone_level": 0.28,
        "breath_hz": 0.12,
        "fade_sec": 0.5,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_presets",
        "description": "List built-in focus soundscape presets, noise types, and chord drone banks.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "design_soundscape",
        "description": "Build a normalized focus soundscape mix specification from a preset or custom parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(PRESETS.keys()), "default": "deep-focus"},
                "duration_sec": {"type": "number", "minimum": 0.2, "maximum": 30.0, "default": 2.0},
                "sample_rate": {"type": "integer", "enum": [8000, 16000, 22050, 44100], "default": 16000},
                "noise_layers": {"type": "object", "description": "Optional overrides for white/pink/brown weights."},
                "chord": {"type": "string", "enum": list(CHORD_BANKS.keys())},
                "drone_level": {"type": "number", "minimum": 0.0, "maximum": 0.8},
                "breath_hz": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "fade_sec": {"type": "number", "minimum": 0.0, "maximum": 5.0},
                "seed": {"type": "integer", "default": 2026},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "synthesize_wav",
        "description": "Synthesize a 16-bit mono PCM WAV in memory (base64) or write to an explicit caller .wav path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "Optional spec from design_soundscape."},
                "preset": {"type": "string", "enum": list(PRESETS.keys()), "default": "deep-focus"},
                "duration_sec": {"type": "number", "minimum": 0.1, "maximum": 15.0, "default": 1.0},
                "sample_rate": {"type": "integer", "enum": [8000, 16000, 22050, 44100], "default": 16000},
                "output_path": {"type": "string", "description": "Optional explicit destination .wav path."},
                "include_base64": {"type": "boolean", "default": True},
                "seed": {"type": "integer", "default": 2026},
            },
            "additionalProperties": False,
        },
    },
]


def list_presets() -> dict[str, Any]:
    return {
        "presets": PRESETS,
        "noise_types": ["white", "pink", "brown"],
        "chord_banks": CHORD_BANKS,
        "supported_sample_rates": [8000, 16000, 22050, 44100],
    }


def design_soundscape(
    preset: str = "deep-focus",
    duration_sec: float = 2.0,
    sample_rate: int = 16000,
    noise_layers: dict[str, float] | None = None,
    chord: str | None = None,
    drone_level: float | None = None,
    breath_hz: float | None = None,
    fade_sec: float | None = None,
    seed: int = 2026,
) -> dict[str, Any]:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset: {preset!r}")
    dur = float(duration_sec)
    if not (0.1 <= dur <= 30.0):
        raise ValueError("duration_sec must be between 0.1 and 30.0")
    sr = int(sample_rate)
    if sr not in {8000, 16000, 22050, 44100}:
        raise ValueError(f"Unsupported sample_rate: {sr}")

    base = PRESETS[preset]
    layers = dict(base["noise_layers"])
    if noise_layers is not None:
        if not isinstance(noise_layers, dict):
            raise ValueError("noise_layers must be an object")
        for key, value in noise_layers.items():
            if key not in {"white", "pink", "brown"}:
                raise ValueError(f"Unsupported noise type: {key!r}")
            layers[key] = max(0.0, min(1.0, float(value)))

    chosen_chord = chord if chord is not None else base["chord"]
    if chosen_chord not in CHORD_BANKS:
        raise ValueError(f"Unknown chord bank: {chosen_chord!r}")

    drone = float(base["drone_level"] if drone_level is None else drone_level)
    if not (0.0 <= drone <= 0.8):
        raise ValueError("drone_level must be between 0.0 and 0.8")
    breath = float(base["breath_hz"] if breath_hz is None else breath_hz)
    if not (0.0 <= breath <= 1.0):
        raise ValueError("breath_hz must be between 0.0 and 1.0")
    fade = float(base["fade_sec"] if fade_sec is None else fade_sec)
    fade = max(0.0, min(fade, dur / 2.0))

    return {
        "preset": preset,
        "duration_sec": round(dur, 4),
        "sample_rate": sr,
        "frame_count": int(round(dur * sr)),
        "noise_layers": layers,
        "chord": chosen_chord,
        "frequencies_hz": CHORD_BANKS[chosen_chord],
        "drone_level": round(drone, 4),
        "breath_hz": round(breath, 4),
        "fade_sec": round(fade, 4),
        "seed": int(seed),
    }


def _generate_samples(spec: dict[str, Any]) -> tuple[list[int], float, float]:
    sr = int(spec["sample_rate"])
    n_frames = int(spec["frame_count"])
    layers = spec["noise_layers"]
    w_white = float(layers.get("white", 0.0))
    w_pink = float(layers.get("pink", 0.0))
    w_brown = float(layers.get("brown", 0.0))
    freqs = [float(f) for f in spec["frequencies_hz"]]
    drone_level = float(spec["drone_level"])
    breath_hz = float(spec["breath_hz"])
    fade_frames = int(round(float(spec["fade_sec"]) * sr))
    rng = random.Random(int(spec.get("seed", 2026)))

    # Paul Kellet pink-noise 3-pole approximation state + brown integrator
    b0 = b1 = b2 = 0.0
    brown = 0.0
    raw: list[float] = []
    two_pi = 2.0 * math.pi
    inv_freqs = max(1, len(freqs))

    for i in range(n_frames):
        white = rng.uniform(-1.0, 1.0)
        b0 = 0.99765 * b0 + white * 0.0990460
        b1 = 0.96300 * b1 + white * 0.2965164
        b2 = 0.57000 * b2 + white * 1.0526913
        pink = (b0 + b1 + b2 + white * 0.1848) * 0.22

        brown += white * 0.04
        brown = max(-1.0, min(1.0, brown * 0.995))

        t = i / sr
        noise_mix = w_white * white + w_pink * pink + w_brown * brown

        drone = 0.0
        if drone_level > 0.0 and freqs:
            lfo = 0.8 + 0.2 * math.sin(two_pi * breath_hz * t) if breath_hz > 0.0 else 1.0
            tone_sum = sum(math.sin(two_pi * f * t) for f in freqs) / inv_freqs
            drone = drone_level * lfo * tone_sum

        env = 1.0
        if fade_frames > 0:
            if i < fade_frames:
                env = i / fade_frames
            elif i >= n_frames - fade_frames:
                env = (n_frames - 1 - i) / fade_frames

        raw.append((noise_mix + drone) * env)

    peak_raw = max((abs(s) for s in raw), default=0.0)
    gain = 0.85 / peak_raw if peak_raw > 0.85 else 1.0
    pcm: list[int] = []
    sum_sq = 0.0
    peak_norm = 0.0
    for s in raw:
        val = max(-1.0, min(1.0, s * gain))
        sum_sq += val * val
        if abs(val) > peak_norm:
            peak_norm = abs(val)
        pcm.append(int(round(val * 32767.0)))

    rms = math.sqrt(sum_sq / max(1, len(pcm)))
    rms_dbfs = round(20.0 * math.log10(max(rms, 1e-9)), 2)
    return pcm, rms_dbfs, round(peak_norm, 4)


def synthesize_wav(
    spec: dict[str, Any] | None = None,
    preset: str = "deep-focus",
    duration_sec: float = 1.0,
    sample_rate: int = 16000,
    output_path: str | None = None,
    include_base64: bool = True,
    seed: int = 2026,
) -> dict[str, Any]:
    if spec is None:
        resolved = design_soundscape(
            preset=preset,
            duration_sec=duration_sec,
            sample_rate=sample_rate,
            seed=seed,
        )
    else:
        if not isinstance(spec, dict):
            raise ValueError("spec must be an object")
        resolved = design_soundscape(
            preset=str(spec.get("preset", preset)),
            duration_sec=float(spec.get("duration_sec", duration_sec)),
            sample_rate=int(spec.get("sample_rate", sample_rate)),
            noise_layers=spec.get("noise_layers"),
            chord=spec.get("chord"),
            drone_level=spec.get("drone_level"),
            breath_hz=spec.get("breath_hz"),
            fade_sec=spec.get("fade_sec"),
            seed=int(spec.get("seed", seed)),
        )

    if resolved["duration_sec"] > 15.0:
        raise ValueError("synthesize_wav duration_sec must be <= 15.0")

    pcm, rms_dbfs, peak = _generate_samples(resolved)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(resolved["sample_rate"]))
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    wav_bytes = buf.getvalue()

    written_path: str | None = None
    if output_path is not None:
        target = Path(output_path)
        if target.suffix.lower() != ".wav":
            raise ValueError("output_path must end with .wav")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(wav_bytes)
        written_path = str(target)

    result: dict[str, Any] = {
        "preset": resolved["preset"],
        "sample_rate": resolved["sample_rate"],
        "channels": 1,
        "sample_width_bytes": 2,
        "frame_count": len(pcm),
        "duration_sec": resolved["duration_sec"],
        "byte_size": len(wav_bytes),
        "rms_dbfs": rms_dbfs,
        "peak": peak,
        "sha256": hashlib.sha256(wav_bytes).hexdigest(),
        "output_path": written_path,
    }
    if include_base64:
        result["wav_base64"] = base64.b64encode(wav_bytes).decode("ascii")
    return result


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "list_presets":
            return {"ok": True, "result": list_presets()}
        if tool_name == "design_soundscape":
            return {"ok": True, "result": design_soundscape(**args)}
        if tool_name == "synthesize_wav":
            return {"ok": True, "result": synthesize_wav(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Focus Soundscape Synth CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid --args JSON: {exc}"}))
        return 2
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
