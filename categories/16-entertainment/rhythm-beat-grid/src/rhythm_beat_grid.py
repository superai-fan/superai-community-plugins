"""Pure-Python Bjorklund Euclidean rhythm generator, polyrhythm grid, swing compiler, and MIDI/ABC exporter."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rhythm-beat-grid"

GM_DRUM_NOTES: dict[str, int] = {
    "kick": 36,
    "bass_drum": 36,
    "snare": 38,
    "clap": 39,
    "rim": 37,
    "hat": 42,
    "closed_hat": 42,
    "open_hat": 46,
    "tom_low": 45,
    "tom_mid": 47,
    "tom_high": 50,
    "crash": 49,
    "ride": 51,
    "cowbell": 56,
    "clave": 75,
    "shaker": 70,
    "perc": 60,
}

WORLD_PRESETS: tuple[dict[str, Any], ...] = (
    {"name": "cuban_tresillo", "pulses": 3, "steps": 8, "rotation": 0, "origin": "Cuba / Latin"},
    {"name": "cuban_cinquillo", "pulses": 5, "steps": 8, "rotation": 0, "origin": "Cuba / Caribbean"},
    {"name": "west_african_bell", "pulses": 7, "steps": 12, "rotation": 0, "origin": "West Africa (12/8)"},
    {"name": "bossa_nova_clave", "pulses": 5, "steps": 16, "rotation": 0, "origin": "Brazil"},
    {"name": "persian_khafif", "pulses": 2, "steps": 5, "rotation": 0, "origin": "Persia"},
    {"name": "aksak_turkey", "pulses": 4, "steps": 9, "rotation": 0, "origin": "Turkey / Balkans"},
    {"name": "four_on_floor", "pulses": 4, "steps": 16, "rotation": 0, "origin": "House / Electronic"},
    {"name": "afrobeat_hat", "pulses": 11, "steps": 16, "rotation": 0, "origin": "Afrobeat"},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_euclidean_rhythm",
        "description": "Compute a Bjorklund Euclidean rhythm E(pulses, steps, rotation) with intervals and syncopation metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pulses": {"type": "integer", "description": "Number of hit pulses k (0 <= k <= n)."},
                "steps": {"type": "integer", "description": "Total steps n (1 <= n <= 64)."},
                "rotation": {"type": "integer", "description": "Step rotation offset (default 0)."},
            },
            "required": ["pulses", "steps"],
        },
    },
    {
        "name": "build_polyrhythm_grid",
        "description": "Combine multiple Euclidean or custom tracks into a synchronized LCM step grid and ASCII drum tab.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracks": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Tracks: {name, pulses?, steps?, rotation?, pattern?, midi_note?}.",
                },
                "cycles": {"type": "integer", "description": "Optional minimum bar repetitions (default 1)."},
            },
            "required": ["tracks"],
        },
    },
    {
        "name": "compile_beat_events",
        "description": "Compile a drum pattern with BPM, swing, and accent velocity into MIDI events and ABC percussion notation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracks": {"type": "array", "items": {"type": "object"}, "description": "Track definitions."},
                "bpm": {"type": "number", "description": "Tempo in BPM (default 120)."},
                "swing": {"type": "number", "description": "Swing delay ratio on odd steps (0.0..0.45, default 0.0)."},
                "steps_per_beat": {"type": "integer", "description": "Subdivision per quarter-note beat (default 4)."},
                "bars": {"type": "integer", "description": "Number of loop repetitions (default 1)."},
            },
            "required": ["tracks"],
        },
    },
    {
        "name": "list_world_presets",
        "description": "List classic Euclidean rhythm presets with pattern strings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "integer", "description": "Optional step-count filter (e.g. 8, 12, 16)."},
            },
        },
    },
]


def _bjorklund(pulses: int, steps: int) -> list[int]:
    if steps < 1 or steps > 64:
        raise ValueError("steps must be between 1 and 64.")
    if pulses < 0 or pulses > steps:
        raise ValueError(f"pulses ({pulses}) must be between 0 and steps ({steps}).")
    if pulses == 0:
        return [0] * steps
    if pulses == steps:
        return [1] * steps

    groups = [[1] for _ in range(pulses)] + [[0] for _ in range(steps - pulses)]
    while True:
        first = groups[0]
        last = groups[-1]
        count_first = sum(1 for g in groups if g == first)
        count_last = sum(1 for g in groups if g == last)
        if count_last <= 1 or count_first + count_last != len(groups):
            break
        pair_count = min(count_first, count_last)
        new_groups: list[list[int]] = []
        for i in range(pair_count):
            new_groups.append(groups[i] + groups[len(groups) - 1 - i])
        rem_start = pair_count
        rem_end = len(groups) - pair_count
        new_groups.extend(groups[rem_start:rem_end])
        groups = new_groups
    return [bit for grp in groups for bit in grp]


def _inter_onset_intervals(bits: list[int]) -> list[int]:
    onsets = [i for i, b in enumerate(bits) if b == 1]
    if not onsets:
        return []
    n = len(bits)
    intervals = [onsets[i + 1] - onsets[i] for i in range(len(onsets) - 1)]
    intervals.append((onsets[0] + n) - onsets[-1])
    return intervals


def _syncopation_index(bits: list[int]) -> float:
    n = len(bits)
    pulses = sum(bits)
    if pulses == 0 or pulses == n:
        return 0.0
    # Weight strong beats (divisible by 4, then 2) higher; off-beats contribute syncopation.
    strong_hits = 0.0
    for i, b in enumerate(bits):
        if not b:
            continue
        if i % 4 == 0:
            strong_hits += 1.0
        elif i % 2 == 0:
            strong_hits += 0.6
        else:
            strong_hits += 0.1
    return round(max(0.0, min(1.0, 1.0 - (strong_hits / pulses))), 3)


def generate_euclidean_rhythm(
    pulses: int,
    steps: int,
    rotation: int = 0,
) -> dict[str, Any]:
    """Generate a rotated Bjorklund Euclidean rhythm with intervals and metrics."""
    raw = _bjorklund(int(pulses), int(steps))
    rot = int(rotation) % len(raw)
    rotated = raw[-rot:] + raw[:-rot] if rot else raw
    pattern_str = "".join("x" if b else "." for b in rotated)
    intervals = _inter_onset_intervals(rotated)
    return {
        "notation": f"E({pulses},{steps},{rot})",
        "pulses": int(pulses),
        "steps": int(steps),
        "rotation": rot,
        "bits": rotated,
        "pattern": pattern_str,
        "density": round(sum(rotated) / len(rotated), 3),
        "inter_onset_intervals": intervals,
        "syncopation": _syncopation_index(rotated),
    }


def _resolve_track_bits(track: dict[str, Any]) -> tuple[str, list[int], int]:
    name = str(track.get("name", "perc")).strip() or "perc"
    midi_note = int(track.get("midi_note", GM_DRUM_NOTES.get(name.lower(), 60)))
    if "pattern" in track and track["pattern"] is not None:
        raw_pat = str(track["pattern"]).strip().replace(" ", "")
        if not raw_pat:
            raise ValueError(f"Track '{name}' pattern cannot be empty.")
        bits = [1 if ch in ("x", "X", "1", "#") else 0 for ch in raw_pat]
        return name, bits, midi_note
    pulses = int(track["pulses"])
    steps = int(track["steps"])
    rotation = int(track.get("rotation", 0))
    res = generate_euclidean_rhythm(pulses=pulses, steps=steps, rotation=rotation)
    return name, res["bits"], midi_note


def build_polyrhythm_grid(tracks: list[dict[str, Any]], cycles: int = 1) -> dict[str, Any]:
    """Align multiple tracks onto a shared LCM step grid and render an ASCII drum tab."""
    if not tracks:
        raise ValueError("tracks list cannot be empty.")
    if cycles < 1 or cycles > 8:
        raise ValueError("cycles must be between 1 and 8.")
    parsed: list[tuple[str, list[int], int]] = [_resolve_track_bits(t) for t in tracks]
    lcm_len = 1
    for _, bits, _ in parsed:
        lcm_len = math.lcm(lcm_len, len(bits))
    if lcm_len > 256:
        raise ValueError(f"Polyrhythm LCM length ({lcm_len}) exceeds 256-step limit.")
    total_steps = lcm_len * cycles
    label_w = max(len(name) for name, _, _ in parsed)
    header = " " * (label_w + 2) + "".join(str((i % 4) + 1) if i % 4 == 0 else "." for i in range(total_steps))
    ascii_lines = [header]
    expanded_tracks: list[dict[str, Any]] = []
    for name, bits, midi_note in parsed:
        repeated = (bits * (total_steps // len(bits) + 1))[:total_steps]
        pat_str = "".join("x" if b else "." for b in repeated)
        ascii_lines.append(f"{name.ljust(label_w)} |{pat_str}|")
        expanded_tracks.append(
            {
                "name": name,
                "midi_note": midi_note,
                "base_steps": len(bits),
                "total_steps": total_steps,
                "hit_count": sum(repeated),
                "bits": repeated,
                "pattern": pat_str,
            }
        )
    return {
        "track_count": len(expanded_tracks),
        "lcm_steps": lcm_len,
        "total_steps": total_steps,
        "cycles": cycles,
        "tracks": expanded_tracks,
        "ascii_grid": "\n".join(ascii_lines),
    }


def compile_beat_events(
    tracks: list[dict[str, Any]],
    bpm: float = 120.0,
    swing: float = 0.0,
    steps_per_beat: int = 4,
    bars: int = 1,
) -> dict[str, Any]:
    """Compile tracks into timestamped MIDI-event JSON and ABC percussion notation."""
    if bpm <= 0 or bpm > 320:
        raise ValueError("bpm must be in (0, 320].")
    if swing < 0.0 or swing > 0.45:
        raise ValueError("swing must be between 0.0 and 0.45.")
    if steps_per_beat < 1 or steps_per_beat > 8:
        raise ValueError("steps_per_beat must be between 1 and 8.")
    grid = build_polyrhythm_grid(tracks, cycles=bars)
    step_beats = 1.0 / steps_per_beat
    step_sec = (60.0 / bpm) * step_beats
    events: list[dict[str, Any]] = []

    for tr in grid["tracks"]:
        for step_idx, bit in enumerate(tr["bits"]):
            if not bit:
                continue
            swing_offset = (swing * step_beats) if (step_idx % 2 == 1) else 0.0
            beat_pos = round(step_idx * step_beats + swing_offset, 4)
            time_ms = round((step_idx * step_sec + swing_offset * (60.0 / bpm)) * 1000.0, 2)
            # Accent downbeats and bar starts gently.
            if step_idx % (steps_per_beat * 4) == 0:
                vel = 112
            elif step_idx % steps_per_beat == 0:
                vel = 96
            elif step_idx % 2 == 1:
                vel = 72
            else:
                vel = 84
            events.append(
                {
                    "track": tr["name"],
                    "channel": 10,
                    "midi_note": tr["midi_note"],
                    "step": step_idx,
                    "beat": beat_pos,
                    "time_ms": time_ms,
                    "duration_beats": round(step_beats * 0.5, 4),
                    "velocity": vel,
                }
            )
    events.sort(key=lambda e: (e["step"], -e["velocity"], e["track"]))

    # Emit compact ABC percussion representation (one line per track).
    abc_lines = ["X:1", "T:Euclidean Beat Grid", f"Q:1/4={int(round(bpm))}", "M:4/4", f"L:1/{steps_per_beat * 4}", "K:C perc"]
    for tr in grid["tracks"]:
        tokens: list[str] = []
        for idx, bit in enumerate(tr["bits"]):
            tokens.append("C" if bit else "z")
            if (idx + 1) % (steps_per_beat * 4) == 0 and idx + 1 < len(tr["bits"]):
                tokens.append("|")
        abc_lines.append(f"%% {tr['name']} (note {tr['midi_note']})")
        abc_lines.append("".join(tokens) + "|]")

    return {
        "bpm": bpm,
        "swing": swing,
        "steps_per_beat": steps_per_beat,
        "total_steps": grid["total_steps"],
        "duration_seconds": round(grid["total_steps"] * step_sec, 3),
        "event_count": len(events),
        "events": events,
        "ascii_grid": grid["ascii_grid"],
        "abc_notation": "\n".join(abc_lines),
    }


def list_world_presets(steps: int | None = None) -> dict[str, Any]:
    """List built-in world-music Euclidean rhythm presets."""
    out: list[dict[str, Any]] = []
    for preset in WORLD_PRESETS:
        if steps is not None and preset["steps"] != int(steps):
            continue
        rhythm = generate_euclidean_rhythm(preset["pulses"], preset["steps"], preset["rotation"])
        out.append({**preset, "pattern": rhythm["pattern"], "intervals": rhythm["inter_onset_intervals"]})
    return {"preset_count": len(out), "presets": out}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding rhythm studio function."""
    args = arguments or {}
    if name == "generate_euclidean_rhythm":
        return generate_euclidean_rhythm(
            pulses=int(args["pulses"]),
            steps=int(args["steps"]),
            rotation=int(args.get("rotation", 0)),
        )
    if name == "build_polyrhythm_grid":
        return build_polyrhythm_grid(
            tracks=list(args["tracks"]),
            cycles=int(args.get("cycles", 1)),
        )
    if name == "compile_beat_events":
        return compile_beat_events(
            tracks=list(args["tracks"]),
            bpm=float(args.get("bpm", 120.0)),
            swing=float(args.get("swing", 0.0)),
            steps_per_beat=int(args.get("steps_per_beat", 4)),
            bars=int(args.get("bars", 1)),
        )
    if name == "list_world_presets":
        return list_world_presets(steps=args.get("steps"))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Euclidean Rhythm & Drum Pattern Studio CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
