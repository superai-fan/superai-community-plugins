"""Pure Python 3.12 stdlib chord arpeggio expander, voice-leader, and ABC exporter."""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-music-arpeggio"

NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")

CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "maj7": (0, 4, 7, 11),
    "7": (0, 4, 7, 10),
    "min7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10),
    "dim7": (0, 3, 6, 9),
    "add9": (0, 4, 7, 14),
}

PATTERNS: dict[str, dict[str, Any]] = {
    "up": {"steps": (0, 1, 2, 3), "style": "ascending harp/synth line"},
    "down": {"steps": (3, 2, 1, 0), "style": "descending cascade"},
    "up_down": {"steps": (0, 1, 2, 3, 2, 1), "style": "classic pendulum arpeggio"},
    "down_up": {"steps": (3, 2, 1, 0, 1, 2), "style": "inverted pendulum arpeggio"},
    "alberti": {"steps": (0, 2, 1, 2), "style": "classical Alberti bass (low-high-mid-high)"},
    "broken_3": {"steps": (0, 2, 1, 3), "style": "modern piano broken figure"},
    "waltz": {"steps": (0, 1, 2, 1, 2, 1), "style": "flowing 3/4 or 6/8 accompaniment"},
    "skip_up": {"steps": (0, 2, 1, 3, 2, 4), "style": "wide interval ballad shimmer"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_patterns",
        "description": "List available arpeggio patterns with step recipes and stylistic descriptions.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "expand_chord_arpeggio",
        "description": "Expand a chord symbol into timed MIDI and note-name arpeggio events.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {
                "chord": {"type": "string"},
                "pattern": {"type": "string", "default": "up"},
                "octave": {"type": "integer", "minimum": 1, "maximum": 6, "default": 4},
                "inversion": {"type": "integer", "minimum": 0, "maximum": 3, "default": 0},
                "bpm": {"type": "number", "minimum": 30, "maximum": 300, "default": 120},
                "repeats": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
            },
        },
    },
    {
        "name": "voice_lead_progression",
        "description": "Choose smooth inversions minimizing semitone movement between consecutive chords.",
        "inputSchema": {
            "type": "object",
            "required": ["chords"],
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}},
                "octave": {"type": "integer", "minimum": 1, "maximum": 6, "default": 4},
            },
        },
    },
    {
        "name": "export_progression_abc",
        "description": "Expand a voice-led chord progression into arpeggio events and ABC music notation.",
        "inputSchema": {
            "type": "object",
            "required": ["chords"],
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}},
                "pattern": {"type": "string", "default": "alberti"},
                "octave": {"type": "integer", "minimum": 1, "maximum": 6, "default": 4},
                "bpm": {"type": "number", "minimum": 30, "maximum": 300, "default": 120},
                "title": {"type": "string", "default": "Arpeggio Study"},
                "use_voice_leading": {"type": "boolean", "default": True},
            },
        },
    },
]


def _parse_chord(symbol: str) -> tuple[str, int, str, tuple[int, ...], bool]:
    raw = symbol.strip().split("/")[0].strip()
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(.*)", raw)
    if not m:
        raise ValueError(f"Cannot parse chord symbol: {symbol!r}.")
    root_name = m.group(1).upper() + m.group(2).replace("♯", "#").replace("♭", "b")
    if root_name not in NOTE_TO_PC:
        raise ValueError(f"Unsupported root note: {root_name!r}.")
    root_pc = NOTE_TO_PC[root_name]
    use_flats = "b" in root_name or root_name == "F"
    q = m.group(3).strip().lower()
    if q in {"", "maj", "major"}:
        qual = "maj"
    elif q in {"m", "min", "minor", "-"}:
        qual = "min"
    elif q in {"dim", "°", "o"}:
        qual = "dim"
    elif q in {"aug", "+"}:
        qual = "aug"
    elif q == "sus2":
        qual = "sus2"
    elif q in {"sus4", "sus"}:
        qual = "sus4"
    elif q in {"maj7", "m7+", "Δ7"}:
        qual = "maj7"
    elif q in {"7", "dom7"}:
        qual = "7"
    elif q in {"m7", "min7", "-7"}:
        qual = "min7"
    elif q in {"m7b5", "ø", "ø7"}:
        qual = "m7b5"
    elif q in {"dim7", "°7", "o7"}:
        qual = "dim7"
    elif q == "add9":
        qual = "add9"
    else:
        raise ValueError(f"Unsupported chord quality {m.group(3)!r} in {symbol!r}.")
    return root_name, root_pc, qual, CHORD_INTERVALS[qual], use_flats


def _midi_to_name(midi: int, use_flats: bool = False) -> str:
    names = FLAT_NAMES if use_flats else SHARP_NAMES
    octave = (midi // 12) - 1
    return f"{names[midi % 12]}{octave}"


def _midi_to_abc(midi: int) -> str:
    # C4 (MIDI 60) -> 'C', C5 (MIDI 72) -> 'c', C3 (MIDI 48) -> 'C,'
    abc_pcs = ("C", "^C", "D", "^D", "E", "F", "^F", "G", "^G", "A", "^A", "B")
    base = abc_pcs[midi % 12]
    octave = (midi // 12) - 1
    if octave >= 5:
        return base.lower() + ("'" * (octave - 5))
    return base + ("," * max(0, 4 - octave))


def _voiced_midi(root_pc: int, intervals: tuple[int, ...], octave: int, inversion: int) -> list[int]:
    base_midi = (octave + 1) * 12 + root_pc
    notes = [base_midi + iv for iv in intervals]
    inv = inversion % len(notes)
    for _ in range(inv):
        notes.append(notes.pop(0) + 12)
    return sorted(notes)


def list_patterns() -> dict[str, Any]:
    """List supported arpeggio patterns."""
    return {
        "pattern_count": len(PATTERNS),
        "patterns": [
            {"name": k, "steps": list(v["steps"]), "length": len(v["steps"]), "style": v["style"]}
            for k, v in PATTERNS.items()
        ],
    }


def _pattern_events(
    voiced: list[int],
    pattern: str,
    bpm: float,
    repeats: int,
    start_ms: float,
    use_flats: bool,
) -> tuple[list[dict[str, Any]], float]:
    steps = PATTERNS[pattern]["steps"]
    step_ms = (60000.0 / bpm) / 2.0  # eighth-note steps
    pool = voiced + [n + 12 for n in voiced]
    events: list[dict[str, Any]] = []
    t = start_ms
    for _ in range(repeats):
        for s_idx in steps:
            midi = pool[s_idx % len(pool)]
            events.append({
                "note": _midi_to_name(midi, use_flats),
                "midi": midi,
                "abc": _midi_to_abc(midi),
                "start_ms": round(t, 2),
                "duration_ms": round(step_ms, 2),
            })
            t += step_ms
    return events, t


def expand_chord_arpeggio(
    chord: str,
    pattern: str = "up",
    octave: int = 4,
    inversion: int = 0,
    bpm: float = 120.0,
    repeats: int = 1,
) -> dict[str, Any]:
    """Expand a single chord into timed arpeggio note events."""
    if pattern not in PATTERNS:
        raise ValueError(f"Unknown pattern {pattern!r}. Valid: {sorted(PATTERNS)}.")
    if not (1 <= octave <= 6):
        raise ValueError("octave must be between 1 and 6.")
    if not (30 <= bpm <= 300):
        raise ValueError("bpm must be between 30 and 300.")
    if not (1 <= repeats <= 4):
        raise ValueError("repeats must be between 1 and 4.")
    _, root_pc, qual, intervals, use_flats = _parse_chord(chord)
    voiced = _voiced_midi(root_pc, intervals, octave, inversion)
    events, end_ms = _pattern_events(voiced, pattern, bpm, repeats, 0.0, use_flats)
    return {
        "chord": chord,
        "quality": qual,
        "pattern": pattern,
        "octave": octave,
        "inversion": inversion,
        "bpm": bpm,
        "voiced_notes": [_midi_to_name(m, use_flats) for m in voiced],
        "voiced_midi": voiced,
        "event_count": len(events),
        "total_duration_ms": round(end_ms, 2),
        "events": events,
    }


def _voicing_distance(a: list[int], b: list[int]) -> int:
    # Pairwise sum of absolute semitone movement using nearest matching lengths
    n = min(len(a), len(b))
    core = sum(abs(a[i] - b[i]) for i in range(n))
    return core + abs(len(a) - len(b)) * 3


def voice_lead_progression(chords: list[str], octave: int = 4) -> dict[str, Any]:
    """Select minimal-movement inversions across a chord progression."""
    if not isinstance(chords, list) or not chords:
        raise ValueError("chords must be a non-empty list.")
    if not (1 <= octave <= 6):
        raise ValueError("octave must be between 1 and 6.")

    results: list[dict[str, Any]] = []
    prev_voiced: list[int] | None = None
    total_cost = 0

    for idx, sym in enumerate(chords):
        _, root_pc, qual, intervals, use_flats = _parse_chord(sym)
        if prev_voiced is None:
            best_inv = 0
            best_v = _voiced_midi(root_pc, intervals, octave, 0)
            step_cost = 0
        else:
            candidates = []
            for inv in range(len(intervals)):
                for oct_shift in (-1, 0, 1):
                    oct_use = octave + oct_shift
                    if 1 <= oct_use <= 6:
                        v = _voiced_midi(root_pc, intervals, oct_use, inv)
                        cost = _voicing_distance(prev_voiced, v)
                        candidates.append((cost, inv, v))
            step_cost, best_inv, best_v = min(candidates, key=lambda x: (x[0], x[1]))
        total_cost += step_cost
        prev_voiced = best_v
        results.append({
            "index": idx,
            "chord": sym,
            "quality": qual,
            "inversion": best_inv,
            "midi": best_v,
            "notes": [_midi_to_name(m, use_flats) for m in best_v],
            "step_semitones": step_cost,
        })

    avg_cost = total_cost / max(len(chords) - 1, 1)
    return {
        "chord_count": len(chords),
        "total_voice_leading_distance": total_cost,
        "avg_step_distance": round(avg_cost, 2),
        "voicings": results,
    }


def export_progression_abc(
    chords: list[str],
    pattern: str = "alberti",
    octave: int = 4,
    bpm: float = 120.0,
    title: str = "Arpeggio Study",
    use_voice_leading: bool = True,
) -> dict[str, Any]:
    """Expand a chord progression into arpeggio events and ABC notation."""
    if pattern not in PATTERNS:
        raise ValueError(f"Unknown pattern {pattern!r}. Valid: {sorted(PATTERNS)}.")
    if use_voice_leading:
        vl = voice_lead_progression(chords, octave=octave)
        voicing_list = vl["voicings"]
        vl_dist = vl["total_voice_leading_distance"]
    else:
        voicing_list = []
        for sym in chords:
            _, root_pc, _, intervals, use_flats = _parse_chord(sym)
            m = _voiced_midi(root_pc, intervals, octave, 0)
            voicing_list.append({"chord": sym, "midi": m, "notes": [_midi_to_name(x, use_flats) for x in m]})
        vl_dist = 0

    all_events: list[dict[str, Any]] = []
    bars: list[str] = []
    t = 0.0
    for item in voicing_list:
        _, _, _, _, use_flats = _parse_chord(item["chord"])
        evs, t = _pattern_events(item["midi"], pattern, bpm, 1, t, use_flats)
        all_events.extend(evs)
        bar_notes = " ".join(e["abc"] for e in evs)
        bars.append(f'"{item["chord"]}" {bar_notes}')

    meter = "3/4" if pattern == "waltz" else "4/4"
    abc_lines = [
        "X:1",
        f"T:{title}",
        f"M:{meter}",
        "L:1/8",
        f"Q:1/4={int(round(bpm))}",
        "K:C",
        " | ".join(bars) + " |]",
    ]
    return {
        "title": title,
        "pattern": pattern,
        "bpm": bpm,
        "use_voice_leading": use_voice_leading,
        "total_voice_leading_distance": vl_dist,
        "event_count": len(all_events),
        "total_duration_ms": round(t, 2),
        "abc": "\n".join(abc_lines),
        "events": all_events,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "list_patterns":
        return list_patterns()
    if name == "expand_chord_arpeggio":
        return expand_chord_arpeggio(**args)
    if name == "voice_lead_progression":
        return voice_lead_progression(**args)
    if name == "export_progression_abc":
        return export_progression_abc(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Chord Arpeggio Pattern & Voicing Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
