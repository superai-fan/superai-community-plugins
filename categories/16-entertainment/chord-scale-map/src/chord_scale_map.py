"""Pure Python 3.12 stdlib chord-scale theory, mode builder, and avoid-note analyzer."""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-chord-scale-map"

NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
INTERVAL_LABELS: dict[int, str] = {
    0: "1", 1: "b2", 2: "2", 3: "b3", 4: "3", 5: "4",
    6: "#4/b5", 7: "5", 8: "b6/#5", 9: "6", 10: "b7", 11: "7",
}

CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "maj7": (0, 4, 7, 11),
    "maj7#11": (0, 4, 6, 7, 11),
    "7": (0, 4, 7, 10),
    "7alt": (0, 4, 8, 10),
    "min7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10),
    "dim7": (0, 3, 6, 9),
    "sus4": (0, 5, 7),
    "7sus4": (0, 5, 7, 10),
    "minmaj7": (0, 3, 7, 11),
}

SCALES: dict[str, dict[str, Any]] = {
    "ionian": {"intervals": (0, 2, 4, 5, 7, 9, 11), "mood": "bright major"},
    "dorian": {"intervals": (0, 2, 3, 5, 7, 9, 10), "mood": "jazzy minor"},
    "phrygian": {"intervals": (0, 1, 3, 5, 7, 8, 10), "mood": "dark Spanish minor"},
    "lydian": {"intervals": (0, 2, 4, 6, 7, 9, 11), "mood": "dreamy raised-4 major"},
    "mixolydian": {"intervals": (0, 2, 4, 5, 7, 9, 10), "mood": "bluesy dominant"},
    "aeolian": {"intervals": (0, 2, 3, 5, 7, 8, 10), "mood": "natural minor"},
    "locrian": {"intervals": (0, 1, 3, 5, 6, 8, 10), "mood": "half-diminished tense"},
    "melodic_minor": {"intervals": (0, 2, 3, 5, 7, 9, 11), "mood": "tonic jazz minor"},
    "harmonic_minor": {"intervals": (0, 2, 3, 5, 7, 8, 11), "mood": "classical dramatic minor"},
    "lydian_dominant": {"intervals": (0, 2, 4, 6, 7, 9, 10), "mood": "dominant #11 fusion"},
    "altered": {"intervals": (0, 1, 3, 4, 6, 8, 10), "mood": "super-locrian altered dominant"},
    "whole_tone": {"intervals": (0, 2, 4, 6, 8, 10), "mood": "floating symmetrical"},
    "dim_half_whole": {"intervals": (0, 1, 3, 4, 6, 7, 9, 10), "mood": "dominant symmetrical 13b9"},
    "dim_whole_half": {"intervals": (0, 2, 3, 5, 6, 8, 9, 11), "mood": "diminished seventh chord-scale"},
    "major_pentatonic": {"intervals": (0, 2, 4, 7, 9), "mood": "open consonance"},
    "minor_pentatonic": {"intervals": (0, 3, 5, 7, 10), "mood": "rock and blues minor"},
    "blues": {"intervals": (0, 3, 5, 6, 7, 10), "mood": "gritty blues hexatonic"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "match_scales_for_chord",
        "description": "Find compatible parent scales and modes for a chord symbol with avoid notes and tensions.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {
                "chord": {"type": "string"},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 17, "default": 8},
            },
        },
    },
    {
        "name": "build_scale",
        "description": "Build a scale from root and mode name with notes, intervals, and diatonic chords.",
        "inputSchema": {
            "type": "object",
            "required": ["root", "scale"],
            "properties": {
                "root": {"type": "string"},
                "scale": {"type": "string"},
                "prefer_flats": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "find_shared_scales",
        "description": "Find single parent scales fitting all chords in a progression simultaneously.",
        "inputSchema": {
            "type": "object",
            "required": ["chords"],
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
            },
        },
    },
    {
        "name": "analyze_avoid_notes",
        "description": "Classify melody notes against a chord into chord_tone, available_tension, avoid_note, or outside_chromatic.",
        "inputSchema": {
            "type": "object",
            "required": ["chord", "notes"],
            "properties": {
                "chord": {"type": "string"},
                "notes": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def _parse_root(raw: str) -> tuple[str, int, bool]:
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(-?\d*)", raw.strip())
    if not m:
        raise ValueError(f"Invalid note symbol: {raw!r}.")
    name = m.group(1).upper() + m.group(2).replace("♯", "#").replace("♭", "b")
    if name not in NOTE_TO_PC:
        raise ValueError(f"Unsupported note name: {name!r}.")
    use_flats = "b" in name or name in {"F"}
    return name, NOTE_TO_PC[name], use_flats


def _spell(pc: int, use_flats: bool) -> str:
    return (FLAT_NAMES if use_flats else SHARP_NAMES)[pc % 12]


def _parse_chord(symbol: str) -> dict[str, Any]:
    raw = symbol.strip().split("/")[0].strip()
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(.*)", raw)
    if not m:
        raise ValueError(f"Cannot parse chord symbol: {symbol!r}.")
    root_name, root_pc, use_flats = _parse_root(m.group(1) + m.group(2))
    q = m.group(3).strip()
    ql = q.lower()
    if ql in {"", "maj", "major"}:
        qual = "maj"
    elif ql in {"m", "min", "minor", "-"}:
        qual = "min"
    elif ql in {"dim", "°", "o"}:
        qual = "dim"
    elif ql in {"aug", "+"}:
        qual = "aug"
    elif ql in {"maj7#11", "maj7(#11)", "lyd"}:
        qual = "maj7#11"
    elif ql in {"maj7", "Δ7"} or q == "M7":
        qual = "maj7"
    elif ql in {"7alt", "alt", "7b9#9", "7#5b9"}:
        qual = "7alt"
    elif ql in {"7sus4", "9sus4"}:
        qual = "7sus4"
    elif ql in {"sus4", "sus"}:
        qual = "sus4"
    elif ql in {"7", "dom7", "9", "13"}:
        qual = "7"
    elif ql in {"m7", "min7", "-7", "m9", "m11"}:
        qual = "min7"
    elif ql in {"m7b5", "min7b5", "ø", "ø7"}:
        qual = "m7b5"
    elif ql in {"dim7", "°7", "o7"}:
        qual = "dim7"
    elif ql in {"mmaj7", "minmaj7", "m(maj7)"}:
        qual = "minmaj7"
    else:
        raise ValueError(f"Unsupported chord quality {q!r} in {symbol!r}.")
    intervals = CHORD_INTERVALS[qual]
    pcs = {(root_pc + iv) % 12 for iv in intervals}
    return {
        "symbol": symbol.strip(),
        "root": root_name,
        "root_pc": root_pc,
        "quality": qual,
        "intervals": intervals,
        "pitch_classes": pcs,
        "use_flats": use_flats,
    }


def _classify_non_chord_interval(iv: int, chord_intervals: tuple[int, ...]) -> str:
    # Avoid note = minor 2nd (1 semitone) above any chord tone except root-7th or maj7/9
    for ct in chord_intervals:
        if (iv - ct) % 12 == 1 and iv not in chord_intervals:
            return "avoid_note"
    return "available_tension"


def match_scales_for_chord(chord: str, max_results: int = 8) -> dict[str, Any]:
    """Rank compatible scales and modes for a chord symbol with avoid-note metadata."""
    if not (1 <= max_results <= len(SCALES)):
        raise ValueError(f"max_results must be between 1 and {len(SCALES)}.")
    ch = _parse_chord(chord)
    ch_iv_set = set(ch["intervals"])
    matches: list[dict[str, Any]] = []

    for s_name, spec in SCALES.items():
        s_ivs = spec["intervals"]
        s_set = set(s_ivs)
        if not ch_iv_set.issubset(s_set):
            # Pentatonic/blues are allowed if they contain root + 3rd (or 5th) and no clashing tones
            if s_name in {"major_pentatonic", "minor_pentatonic", "blues"}:
                if ch["quality"] in {"maj", "maj7"} and s_name == "major_pentatonic":
                    pass
                elif ch["quality"] in {"min", "min7"} and s_name in {"minor_pentatonic", "blues"}:
                    pass
                elif ch["quality"] == "7" and s_name in {"minor_pentatonic", "blues"}:
                    pass
                else:
                    continue
            else:
                continue

        avoid: list[str] = []
        tensions: list[str] = []
        for iv in s_ivs:
            if iv in ch_iv_set:
                continue
            cls = _classify_non_chord_interval(iv, ch["intervals"])
            note = _spell((ch["root_pc"] + iv) % 12, ch["use_flats"])
            if cls == "avoid_note":
                avoid.append(note)
            else:
                tensions.append(note)

        # Higher rank for zero avoid notes and complete chord-tone coverage
        coverage = len(ch_iv_set & s_set) / len(ch_iv_set)
        rank_score = round(coverage * 100 - len(avoid) * 12 + len(tensions) * 3, 1)
        notes = [_spell((ch["root_pc"] + iv) % 12, ch["use_flats"]) for iv in s_ivs]
        matches.append({
            "scale": f"{ch['root']} {s_name}",
            "mode": s_name,
            "mood": spec["mood"],
            "notes": notes,
            "intervals": [INTERVAL_LABELS[iv] for iv in s_ivs],
            "available_tensions": tensions,
            "avoid_notes": avoid,
            "score": rank_score,
        })

    matches.sort(key=lambda m: (-m["score"], m["mode"]))
    return {
        "chord": ch["symbol"],
        "quality": ch["quality"],
        "chord_tones": [_spell((ch["root_pc"] + iv) % 12, ch["use_flats"]) for iv in ch["intervals"]],
        "match_count": len(matches),
        "scales": matches[:max_results],
    }


def _infer_triad_suffix(scale_set: set[int], root_iv: int) -> str:
    has_maj3 = (root_iv + 4) % 12 in scale_set
    has_min3 = (root_iv + 3) % 12 in scale_set
    has_p5 = (root_iv + 7) % 12 in scale_set
    has_d5 = (root_iv + 6) % 12 in scale_set
    has_a5 = (root_iv + 8) % 12 in scale_set
    if has_maj3 and has_p5:
        return ""
    if has_min3 and has_p5:
        return "m"
    if has_min3 and has_d5:
        return "dim"
    if has_maj3 and has_a5:
        return "aug"
    return "5"


def build_scale(root: str, scale: str, prefer_flats: bool = False) -> dict[str, Any]:
    """Construct a scale with note spellings, intervals, and diatonic triads."""
    root_name, root_pc, root_flat = _parse_root(root)
    key = scale.strip().lower().replace(" ", "_").replace("-", "_")
    if key not in SCALES:
        raise ValueError(f"Unknown scale {scale!r}. Valid: {sorted(SCALES)}.")
    spec = SCALES[key]
    ivs = spec["intervals"]
    use_flats = prefer_flats or root_flat
    notes = [_spell((root_pc + iv) % 12, use_flats) for iv in ivs]
    s_set = set(ivs)
    diatonic_chords = []
    if len(ivs) == 7:
        for deg, iv in enumerate(ivs, start=1):
            c_root = _spell((root_pc + iv) % 12, use_flats)
            suffix = _infer_triad_suffix(s_set, iv)
            diatonic_chords.append({"degree": deg, "chord": c_root + suffix})
    return {
        "root": root_name,
        "scale": key,
        "mood": spec["mood"],
        "semitones": list(ivs),
        "intervals": [INTERVAL_LABELS[iv] for iv in ivs],
        "notes": notes,
        "diatonic_triads": diatonic_chords,
    }


def find_shared_scales(chords: list[str], max_results: int = 8) -> dict[str, Any]:
    """Find parent scales containing all pitch classes across a chord progression."""
    if not isinstance(chords, list) or not chords:
        raise ValueError("chords must be a non-empty list of chord symbols.")
    parsed = [_parse_chord(c) for c in chords]
    all_pcs: set[int] = set()
    for ch in parsed:
        all_pcs.update(ch["pitch_classes"])

    core_modes = ("ionian", "aeolian", "dorian", "mixolydian", "lydian", "harmonic_minor", "melodic_minor")
    found: list[dict[str, Any]] = []
    for tonic_pc in range(12):
        for mode in core_modes:
            s_pcs = {(tonic_pc + iv) % 12 for iv in SCALES[mode]["intervals"]}
            covered = len(all_pcs & s_pcs)
            if covered == len(all_pcs):
                use_flats = tonic_pc in {1, 3, 5, 8, 10}
                root_name = _spell(tonic_pc, use_flats)
                found.append({
                    "scale": f"{root_name} {mode}",
                    "root": root_name,
                    "mode": mode,
                    "mood": SCALES[mode]["mood"],
                    "notes": [_spell((tonic_pc + iv) % 12, use_flats) for iv in SCALES[mode]["intervals"]],
                    "starts_on_first_chord_root": tonic_pc == parsed[0]["root_pc"],
                })
    # Prefer scales matching first or last chord root, then ionian/aeolian
    last_pc = parsed[-1]["root_pc"]
    found.sort(
        key=lambda x: (
            0 if NOTE_TO_PC[x["root"]] == last_pc else 1,
            0 if x["mode"] in {"ionian", "aeolian"} else 1,
            x["mode"],
        )
    )
    return {
        "chords": chords,
        "unique_pitch_classes": len(all_pcs),
        "exact_match_count": len(found),
        "shared_scales": found[:max_results],
    }


def analyze_avoid_notes(chord: str, notes: list[str]) -> dict[str, Any]:
    """Classify candidate melody notes over a chord."""
    if not isinstance(notes, list) or not notes:
        raise ValueError("notes must be a non-empty list of note names.")
    ch = _parse_chord(chord)
    ch_iv_set = set(ch["intervals"])
    classified: list[dict[str, Any]] = []
    for raw in notes:
        name, pc, _ = _parse_root(raw)
        iv = (pc - ch["root_pc"]) % 12
        if iv in ch_iv_set:
            role = "chord_tone"
        elif any((iv - ct) % 12 == 1 for ct in ch["intervals"]):
            role = "avoid_note"
        elif iv in {2, 5, 6, 9, 10, 11}:
            role = "available_tension"
        else:
            role = "outside_chromatic"
        classified.append({
            "note": name,
            "interval": INTERVAL_LABELS[iv],
            "role": role,
        })
    return {
        "chord": ch["symbol"],
        "chord_tones": [x["note"] for x in classified if x["role"] == "chord_tone"],
        "avoid_notes": [x["note"] for x in classified if x["role"] == "avoid_note"],
        "available_tensions": [x["note"] for x in classified if x["role"] == "available_tension"],
        "notes": classified,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "match_scales_for_chord":
        return match_scales_for_chord(**args)
    if name == "build_scale":
        return build_scale(**args)
    if name == "find_shared_scales":
        return find_shared_scales(**args)
    if name == "analyze_avoid_notes":
        return analyze_avoid_notes(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Scale-to-Chord Compatibility & Mode Finder CLI")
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
