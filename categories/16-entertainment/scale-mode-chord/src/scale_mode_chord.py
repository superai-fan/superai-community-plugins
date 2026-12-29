"""Pure-Python jazz harmony lab: tritone subs, secondary dominants, modal interchange, and reharmonization."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-scale-mode-chord"

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
NOTE_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "Fb": 4,
    "F": 5, "E#": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10,
    "Bb": 10, "B": 11, "Cb": 11,
}
FLAT_KEYS = {"F", "Bb", "Eb", "Ab", "Db", "Gb", "C"}

BORROWED_BY_MODE: dict[str, list[tuple[int, str, str, str]]] = {
    "aeolian": [
        (3, "maj7", "bIIImaj7", "warm cinematic lift"),
        (5, "m7", "iv7", "classic minor plagal cadence"),
        (8, "maj7", "bVImaj7", "bittersweet deceptive move"),
        (10, "7", "bVII7", "backdoor dominant resolution"),
    ],
    "dorian": [
        (5, "7", "IV7", "bright Dorian lift over tonic"),
        (3, "maj7", "bIIImaj7", "floating modal color"),
        (10, "maj7", "bVIImaj7", "open modern cadence"),
    ],
    "lydian": [
        (2, "maj7", "II7/IImaj7", "luminous raised-4th sparkle"),
        (6, "m7b5", "#ivø7", "suspended Lydian tension"),
    ],
    "phrygian": [
        (1, "maj7", "bIImaj7", "Neapolitan / Spanish tension"),
        (10, "m7", "bvii7", "dark stepwise pull"),
    ],
    "mixolydian": [
        (7, "m7", "v7", "relaxed folk dominant"),
        (10, "maj7", "bVIImaj7", "anthem rock cadence"),
    ],
}

DIATONIC_MAJOR = [
    (0, "maj7", "Imaj7"),
    (2, "m7", "ii7"),
    (4, "m7", "iii7"),
    (5, "maj7", "IVmaj7"),
    (7, "7", "V7"),
    (9, "m7", "vi7"),
    (11, "m7b5", "viiø7"),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "get_tritone_substitution",
        "description": "Compute the tritone substitute (bII7) for a dominant 7th chord and verify shared guide tones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chord": {"type": "string", "description": "Dominant chord symbol (e.g. G7, D7, Bb7)."},
                "prefer_flats": {"type": "boolean", "description": "Use flat spelling (default true)."},
            },
            "required": ["chord"],
        },
    },
    {
        "name": "list_secondary_dominants",
        "description": "List secondary dominants (V7/ii..V7/vi) and their tritone substitutes for a major key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Tonic major key (e.g. C, F, G, Eb)."},
            },
            "required": ["key"],
        },
    },
    {
        "name": "get_borrowed_chords",
        "description": "Return modal-interchange chords borrowed from parallel modes (aeolian, dorian, lydian, phrygian, mixolydian).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Home major key tonic."},
                "source_mode": {"type": "string", "enum": list(BORROWED_BY_MODE.keys()) + ["all"]},
            },
            "required": ["key"],
        },
    },
    {
        "name": "suggest_reharmonization",
        "description": "Suggest tritone subs, secondary dominants, and modal-interchange swaps for a chord progression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Tonic major key."},
                "chords": {"type": "array", "items": {"type": "string"}, "description": "Ordered chord symbols."},
            },
            "required": ["key", "chords"],
        },
    },
]


def _parse_root_and_suffix(symbol: str) -> tuple[str, int, str]:
    cleaned = symbol.strip().replace("♯", "#").replace("♭", "b")
    m = re.fullmatch(r"([A-Ga-g][#b]?)(.*)", cleaned)
    if not m:
        raise ValueError(f"Invalid chord symbol: {symbol!r}")
    root = m.group(1)[0].upper() + m.group(1)[1:]
    if root not in NOTE_PC:
        raise ValueError(f"Unsupported root note: {root!r}")
    return root, NOTE_PC[root], m.group(2).strip()


def _name(pc: int, use_flats: bool) -> str:
    return (FLAT_NAMES if use_flats else SHARP_NAMES)[pc % 12]


def _use_flats_for_key(key: str) -> bool:
    clean = key.strip()
    return clean in FLAT_KEYS or "b" in clean


def get_tritone_substitution(chord: str, prefer_flats: bool = True) -> dict[str, Any]:
    """Compute tritone substitute chord and prove shared guide tones (3rd <-> 7th swap)."""
    root, root_pc, suffix = _parse_root_and_suffix(chord)
    sub_pc = (root_pc + 6) % 12
    sub_root = _name(sub_pc, prefer_flats)
    orig_3rd = (root_pc + 4) % 12
    orig_7th = (root_pc + 10) % 12
    sub_3rd = (sub_pc + 4) % 12
    sub_7th = (sub_pc + 10) % 12
    is_dom = "7" in suffix and "maj" not in suffix.lower() and not suffix.startswith("m")
    guide_match = (orig_3rd == sub_7th) and (orig_7th == sub_3rd)
    return {
        "original_chord": chord.strip(),
        "original_root": root,
        "is_dominant_7": is_dom,
        "substitute_chord": f"{sub_root}7",
        "original_guide_tones": [_name(orig_3rd, prefer_flats), _name(orig_7th, prefer_flats)],
        "substitute_guide_tones": [_name(sub_3rd, prefer_flats), _name(sub_7th, prefer_flats)],
        "shared_guide_tones": guide_match,
        "voice_leading_resolution": f"Chromatic bass descends from {sub_root} by 1 semitone to {_name((root_pc + 5) % 12, prefer_flats)}.",
    }


def list_secondary_dominants(key: str) -> dict[str, Any]:
    """Return all diatonic secondary dominants V7/X and their tritone substitutes."""
    tonic_name, tonic_pc, _ = _parse_root_and_suffix(key)
    use_flats = _use_flats_for_key(tonic_name)
    targets = [
        (2, "ii", "m7"),
        (4, "iii", "m7"),
        (5, "IV", "maj7"),
        (7, "V", "7"),
        (9, "vi", "m7"),
    ]
    entries: list[dict[str, Any]] = []
    for deg_offset, roman_target, target_qual in targets:
        t_pc = (tonic_pc + deg_offset) % 12
        dom_pc = (t_pc + 7) % 12
        sub_pc = (dom_pc + 6) % 12
        target_chord = f"{_name(t_pc, use_flats)}{target_qual}"
        dom_chord = f"{_name(dom_pc, use_flats)}7"
        sub_chord = f"{_name(sub_pc, use_flats)}7"
        entries.append(
            {
                "function": f"V7/{roman_target}",
                "target_chord": target_chord,
                "secondary_dominant": dom_chord,
                "tritone_sub": sub_chord,
                "resolution_bass_step": f"{_name(dom_pc, use_flats)} -> {_name(t_pc, use_flats)}",
            }
        )
    return {"key": tonic_name, "secondary_dominants": entries}


def get_borrowed_chords(key: str, source_mode: str = "all") -> dict[str, Any]:
    """List modal-interchange chords borrowed from parallel modes."""
    tonic_name, tonic_pc, _ = _parse_root_and_suffix(key)
    use_flats = _use_flats_for_key(tonic_name)
    mode_key = source_mode.strip().lower()
    if mode_key != "all" and mode_key not in BORROWED_BY_MODE:
        raise ValueError(f"Unsupported source_mode {source_mode!r}.")
    modes = list(BORROWED_BY_MODE.keys()) if mode_key == "all" else [mode_key]
    borrowed: list[dict[str, Any]] = []
    for m in modes:
        for offset, qual, roman, color in BORROWED_BY_MODE[m]:
            root_str = _name(tonic_pc + offset, use_flats)
            borrowed.append(
                {
                    "source_mode": m,
                    "roman": roman,
                    "chord": f"{root_str}{qual}",
                    "color_note": color,
                }
            )
    return {"key": tonic_name, "source_mode": mode_key, "count": len(borrowed), "chords": borrowed}


def suggest_reharmonization(key: str, chords: list[str]) -> dict[str, Any]:
    """Annotate a progression with tritone, relative-minor/major, and modal-interchange swaps."""
    if not chords:
        raise ValueError("chords list cannot be empty.")
    tonic_name, tonic_pc, _ = _parse_root_and_suffix(key)
    use_flats = _use_flats_for_key(tonic_name)
    sec_doms = {entry["target_chord"]: entry["secondary_dominant"] for entry in list_secondary_dominants(tonic_name)["secondary_dominants"]}
    suggestions: list[dict[str, Any]] = []
    for idx, ch in enumerate(chords):
        root, pc, suffix = _parse_root_and_suffix(ch)
        rel = (pc - tonic_pc) % 12
        alts: list[dict[str, str]] = []
        if "7" in suffix and "maj" not in suffix.lower() and not suffix.startswith("m"):
            sub = get_tritone_substitution(ch, prefer_flats=use_flats)["substitute_chord"]
            alts.append({"type": "tritone_substitution", "chord": sub, "reason": "Preserves 3rd/7th guide tones with chromatic bass."})
        if rel == 0 and "maj" in suffix.lower():
            alts.append({"type": "tonic_relative", "chord": f"{_name(pc + 9, use_flats)}m7", "reason": "Deceptive vi7 shares 3 common tones with Imaj7."})
            alts.append({"type": "tonic_mediant", "chord": f"{_name(pc + 4, use_flats)}m7", "reason": "iii7 offers softer tonic prolongation."})
        if rel == 5:
            alts.append({"type": "modal_interchange", "chord": f"{_name(pc, use_flats)}m7", "reason": "Borrowed iv7 from parallel Aeolian adds bittersweet pull."})
        if rel == 2 and suffix.startswith("m"):
            alts.append({"type": "modal_interchange", "chord": f"{_name(pc, use_flats)}m7b5", "reason": "Half-diminished iiø7 borrows minor color before V7."})
        lead_in = sec_doms.get(ch)
        if lead_in and idx > 0:
            alts.append({"type": "approach_secondary_dom", "chord": f"{lead_in} -> {ch}", "reason": f"Insert secondary dominant {lead_in} approaching {ch}."})
        suggestions.append({"index": idx, "original": ch, "degree_semitones": rel, "alternatives": alts})
    return {
        "key": tonic_name,
        "original_progression": chords,
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding harmony lab function."""
    args = arguments or {}
    if name == "get_tritone_substitution":
        return get_tritone_substitution(chord=str(args["chord"]), prefer_flats=bool(args.get("prefer_flats", True)))
    if name == "list_secondary_dominants":
        return list_secondary_dominants(key=str(args["key"]))
    if name == "get_borrowed_chords":
        return get_borrowed_chords(key=str(args["key"]), source_mode=str(args.get("source_mode", "all")))
    if name == "suggest_reharmonization":
        return suggest_reharmonization(key=str(args["key"]), chords=list(args["chords"]))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Modal Interchange & Chord Substitution Lab CLI")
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
