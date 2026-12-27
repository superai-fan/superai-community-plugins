"""Note Event Quantizer & Groove Swing Lab using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-midi-scale-quant"

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_ALIASES = {"DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#"}

GRID_STEPS_BEAT: dict[str, float] = {
    "1/4": 1.0,
    "1/8": 0.5,
    "1/16": 0.25,
    "1/32": 0.125,
    "1/8t": 1.0 / 3.0,
    "1/16t": 1.0 / 6.0,
}

SCALE_INTERVALS: dict[str, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "pentatonic_major": (0, 2, 4, 7, 9),
    "pentatonic_minor": (0, 3, 5, 7, 10),
    "blues": (0, 3, 5, 6, 7, 10),
    "chromatic": tuple(range(12)),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "quantize_note_events",
        "description": "Quantize note start times to straight/triplet grids with strength, swing %, and humanize jitter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
                "grid": {"type": "string", "enum": list(GRID_STEPS_BEAT.keys()), "default": "1/16"},
                "strength_pct": {"type": "number", "default": 100.0, "minimum": 0.0, "maximum": 100.0},
                "swing_pct": {"type": "number", "default": 50.0, "minimum": 50.0, "maximum": 75.0},
                "humanize_beat": {"type": "number", "default": 0.0},
                "humanize_velocity": {"type": "integer", "default": 0},
                "seed": {"type": "integer", "default": 42},
                "quantize_duration": {"type": "boolean", "default": False},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "snap_notes_to_scale",
        "description": "Snap MIDI note pitches to the nearest pitch inside a specified root and musical scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
                "root": {"type": "string", "default": "C"},
                "scale": {"type": "string", "enum": list(SCALE_INTERVALS.keys()), "default": "minor"},
                "direction": {"type": "string", "enum": ["nearest", "up", "down"], "default": "nearest"},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "cleanup_polyphony",
        "description": "Remove duplicate note triggers, trim same-pitch overlaps, and enforce minimum duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
                "dedup_beat_tol": {"type": "number", "default": 0.02},
                "min_duration_beat": {"type": "number", "default": 0.0625},
                "max_polyphony": {"type": "integer", "default": 0},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "analyze_groove_stats",
        "description": "Compute timing deviation from grid, velocity dynamics, pitch range, and scale conformance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "object"}},
                "grid": {"type": "string", "enum": list(GRID_STEPS_BEAT.keys()), "default": "1/16"},
                "bpm": {"type": "number", "default": 120.0},
                "root": {"type": "string", "default": "C"},
                "scale": {"type": "string", "enum": list(SCALE_INTERVALS.keys()), "default": "chromatic"},
            },
            "required": ["notes"],
        },
    },
]


def _pitch_to_name(midi_pitch: int) -> str:
    octave = (midi_pitch // 12) - 1
    return f"{NOTE_NAMES[midi_pitch % 12]}{octave}"


def _parse_root(root: str) -> int:
    clean = root.strip().upper()
    clean = FLAT_ALIASES.get(clean, clean)
    if clean not in NOTE_NAMES:
        raise ValueError(f"Unsupported root note: {root}")
    return NOTE_NAMES.index(clean)


def _normalize_note(note: dict[str, Any]) -> dict[str, Any]:
    pitch = int(note["pitch"])
    if not (0 <= pitch <= 127):
        raise ValueError(f"MIDI pitch out of range 0..127: {pitch}")
    start_beat = float(note["start_beat"])
    if start_beat < 0.0:
        start_beat = 0.0
    duration_beat = max(0.01, float(note.get("duration_beat", 0.25)))
    velocity = max(1, min(127, int(note.get("velocity", 96))))
    channel = max(0, min(15, int(note.get("channel", 0))))
    return {
        "pitch": pitch,
        "note_name": _pitch_to_name(pitch),
        "start_beat": start_beat,
        "duration_beat": duration_beat,
        "velocity": velocity,
        "channel": channel,
    }


def _scale_pitch_classes(root: str, scale: str) -> set[int]:
    if scale not in SCALE_INTERVALS:
        raise ValueError(f"Unsupported scale: {scale}")
    root_pc = _parse_root(root)
    return {(root_pc + interval) % 12 for interval in SCALE_INTERVALS[scale]}


def quantize_note_events(
    notes: list[dict[str, Any]],
    grid: str = "1/16",
    strength_pct: float = 100.0,
    swing_pct: float = 50.0,
    humanize_beat: float = 0.0,
    humanize_velocity: int = 0,
    seed: int = 42,
    quantize_duration: bool = False,
) -> dict[str, Any]:
    """Quantize note events to a musical grid with strength, swing, and seeded humanization."""
    if grid not in GRID_STEPS_BEAT:
        raise ValueError(f"Unsupported grid: {grid}. Expected one of {list(GRID_STEPS_BEAT.keys())}.")
    if not (0.0 <= strength_pct <= 100.0):
        raise ValueError("strength_pct must be between 0 and 100.")
    if not (50.0 <= swing_pct <= 75.0):
        raise ValueError("swing_pct must be between 50 and 75.")
    if not notes:
        raise ValueError("notes must be a non-empty list.")

    step = GRID_STEPS_BEAT[grid]
    strength = strength_pct / 100.0
    swing_shift = ((swing_pct - 50.0) / 50.0) * step
    rng = random.Random(int(seed))
    out: list[dict[str, Any]] = []
    shifts: list[float] = []

    for raw in notes:
        n = _normalize_note(raw)
        grid_idx = round(n["start_beat"] / step)
        target = grid_idx * step
        if grid_idx % 2 == 1 and swing_shift > 0.0:
            target += swing_shift
        quantized_start = n["start_beat"] + (target - n["start_beat"]) * strength
        if humanize_beat > 0.0:
            quantized_start += rng.uniform(-humanize_beat, humanize_beat)
        quantized_start = max(0.0, quantized_start)
        shifts.append(abs(quantized_start - n["start_beat"]))

        dur = n["duration_beat"]
        if quantize_duration:
            dur = max(step * 0.5, round(dur / step) * step)
        vel = n["velocity"]
        if humanize_velocity > 0:
            vel = max(1, min(127, vel + rng.randint(-humanize_velocity, humanize_velocity)))
        out.append(
            {
                **n,
                "start_beat": round(quantized_start, 5),
                "duration_beat": round(dur, 5),
                "velocity": vel,
            }
        )

    out.sort(key=lambda item: (item["start_beat"], item["pitch"]))
    return {
        "grid": grid,
        "step_beat": round(step, 5),
        "strength_pct": float(strength_pct),
        "swing_pct": float(swing_pct),
        "note_count": len(out),
        "avg_shift_beat": round(sum(shifts) / len(shifts), 5),
        "max_shift_beat": round(max(shifts), 5),
        "notes": out,
    }


def snap_notes_to_scale(
    notes: list[dict[str, Any]],
    root: str = "C",
    scale: str = "minor",
    direction: str = "nearest",
) -> dict[str, Any]:
    """Snap out-of-scale MIDI pitches to the closest pitch in the target scale."""
    if direction not in ("nearest", "up", "down"):
        raise ValueError("direction must be 'nearest', 'up', or 'down'.")
    if not notes:
        raise ValueError("notes must be a non-empty list.")
    allowed_pcs = _scale_pitch_classes(root, scale)
    out: list[dict[str, Any]] = []
    snapped_count = 0

    for raw in notes:
        n = _normalize_note(raw)
        p = n["pitch"]
        if (p % 12) not in allowed_pcs:
            if direction == "up":
                offsets = range(1, 12)
            elif direction == "down":
                offsets = range(-1, -12, -1)
            else:
                offsets = (o for step in range(1, 12) for o in (-step, step))
            new_p = p
            for off in offsets:
                cand = p + off
                if 0 <= cand <= 127 and (cand % 12) in allowed_pcs:
                    new_p = cand
                    break
            snapped_count += 1
            p = new_p
        out.append({**n, "pitch": p, "note_name": _pitch_to_name(p)})

    return {
        "root": root,
        "scale": scale,
        "note_count": len(out),
        "snapped_count": snapped_count,
        "notes": out,
    }


def cleanup_polyphony(
    notes: list[dict[str, Any]],
    dedup_beat_tol: float = 0.02,
    min_duration_beat: float = 0.0625,
    max_polyphony: int = 0,
) -> dict[str, Any]:
    """Deduplicate identical note hits, trim same-pitch overlaps, and optionally cap voices."""
    if not notes:
        raise ValueError("notes must be a non-empty list.")
    normalized = sorted(
        (_normalize_note(n) for n in notes),
        key=lambda item: (item["start_beat"], -item["velocity"], item["pitch"]),
    )

    deduped: list[dict[str, Any]] = []
    removed_dups = 0
    for n in normalized:
        is_dup = False
        for prev in reversed(deduped):
            if n["start_beat"] - prev["start_beat"] > dedup_beat_tol:
                break
            if prev["channel"] == n["channel"] and prev["pitch"] == n["pitch"]:
                is_dup = True
                break
        if is_dup:
            removed_dups += 1
        else:
            deduped.append(dict(n))

    trimmed = 0
    last_by_key: dict[tuple[int, int], dict[str, Any]] = {}
    for n in deduped:
        key = (n["channel"], n["pitch"])
        prev = last_by_key.get(key)
        if prev is not None:
            prev_end = prev["start_beat"] + prev["duration_beat"]
            if prev_end > n["start_beat"]:
                new_dur = max(0.01, n["start_beat"] - prev["start_beat"])
                prev["duration_beat"] = round(new_dur, 5)
                trimmed += 1
        n["duration_beat"] = round(max(min_duration_beat, n["duration_beat"]), 5)
        last_by_key[key] = n

    voice_dropped = 0
    final_notes = deduped
    if max_polyphony > 0:
        active: list[dict[str, Any]] = []
        capped: list[dict[str, Any]] = []
        for n in deduped:
            active = [a for a in active if a["start_beat"] + a["duration_beat"] > n["start_beat"] + 1e-6]
            if len(active) >= max_polyphony:
                voice_dropped += 1
                continue
            active.append(n)
            capped.append(n)
        final_notes = capped

    return {
        "input_count": len(notes),
        "output_count": len(final_notes),
        "duplicates_removed": removed_dups,
        "overlaps_trimmed": trimmed,
        "voices_dropped": voice_dropped,
        "notes": final_notes,
    }


def analyze_groove_stats(
    notes: list[dict[str, Any]],
    grid: str = "1/16",
    bpm: float = 120.0,
    root: str = "C",
    scale: str = "chromatic",
) -> dict[str, Any]:
    """Measure timing deviation, velocity dynamics, density, pitch range, and scale fit."""
    if grid not in GRID_STEPS_BEAT:
        raise ValueError(f"Unsupported grid: {grid}.")
    if bpm <= 0.0:
        raise ValueError("bpm must be positive.")
    if not notes:
        raise ValueError("notes must be a non-empty list.")
    step = GRID_STEPS_BEAT[grid]
    ms_per_beat = 60_000.0 / bpm
    allowed_pcs = _scale_pitch_classes(root, scale)

    norm = [_normalize_note(n) for n in notes]
    errs_beat = [abs(n["start_beat"] - round(n["start_beat"] / step) * step) for n in norm]
    vels = [n["velocity"] for n in norm]
    pitches = [n["pitch"] for n in norm]
    out_of_scale = sum(1 for p in pitches if (p % 12) not in allowed_pcs)
    span_beats = max(0.25, max(n["start_beat"] + n["duration_beat"] for n in norm) - min(n["start_beat"] for n in norm))

    return {
        "note_count": len(norm),
        "grid": grid,
        "bpm": float(bpm),
        "span_beats": round(span_beats, 3),
        "notes_per_beat": round(len(norm) / span_beats, 3),
        "avg_grid_error_beat": round(sum(errs_beat) / len(errs_beat), 5),
        "avg_grid_error_ms": round((sum(errs_beat) / len(errs_beat)) * ms_per_beat, 2),
        "max_grid_error_ms": round(max(errs_beat) * ms_per_beat, 2),
        "velocity_min": min(vels),
        "velocity_max": max(vels),
        "velocity_avg": round(sum(vels) / len(vels), 1),
        "pitch_low": _pitch_to_name(min(pitches)),
        "pitch_high": _pitch_to_name(max(pitches)),
        "out_of_scale_count": out_of_scale,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for midi-scale-quant."""
    args = arguments or {}
    if name == "quantize_note_events":
        return quantize_note_events(**args)
    if name == "snap_notes_to_scale":
        return snap_notes_to_scale(**args)
    if name == "cleanup_polyphony":
        return cleanup_polyphony(**args)
    if name == "analyze_groove_stats":
        return analyze_groove_stats(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Note Event Quantizer & Groove Swing Lab CLI")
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
