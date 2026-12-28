"""Pure-Python music theory, chord progression, voice-leading, and ABC notation plugin."""

from __future__ import annotations

import argparse
import json
import re
import sys
from itertools import permutations
from typing import Any

PLUGIN_ID = "superai-music-chord-studio"

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
FLAT_KEYS = {"F", "Bb", "Eb", "Ab", "Db", "Gb", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm"}
NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0,
    "C#": 1, "Db": 1,
    "D": 2,
    "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4,
    "F": 5, "E#": 5,
    "F#": 6, "Gb": 6,
    "G": 7,
    "G#": 8, "Ab": 8,
    "A": 9,
    "A#": 10, "Bb": 10,
    "B": 11, "Cb": 11,
}

# Ordered longest-match friendly table of chord qualities -> semitone intervals.
CHORD_QUALITIES: dict[str, tuple[str, tuple[int, ...]]] = {
    "": ("major", (0, 4, 7)),
    "maj": ("major", (0, 4, 7)),
    "M": ("major", (0, 4, 7)),
    "m": ("minor", (0, 3, 7)),
    "min": ("minor", (0, 3, 7)),
    "-": ("minor", (0, 3, 7)),
    "dim": ("diminished", (0, 3, 6)),
    "o": ("diminished", (0, 3, 6)),
    "aug": ("augmented", (0, 4, 8)),
    "+": ("augmented", (0, 4, 8)),
    "5": ("power", (0, 7)),
    "sus2": ("sus2", (0, 2, 7)),
    "sus4": ("sus4", (0, 5, 7)),
    "sus": ("sus4", (0, 5, 7)),
    "6": ("major6", (0, 4, 7, 9)),
    "m6": ("minor6", (0, 3, 7, 9)),
    "6/9": ("six_nine", (0, 4, 7, 9, 14)),
    "m6/9": ("minor_six_nine", (0, 3, 7, 9, 14)),
    "7": ("dominant7", (0, 4, 7, 10)),
    "maj7": ("major7", (0, 4, 7, 11)),
    "M7": ("major7", (0, 4, 7, 11)),
    "m7": ("minor7", (0, 3, 7, 10)),
    "min7": ("minor7", (0, 3, 7, 10)),
    "-7": ("minor7", (0, 3, 7, 10)),
    "mMaj7": ("minor_major7", (0, 3, 7, 11)),
    "mM7": ("minor_major7", (0, 3, 7, 11)),
    "dim7": ("diminished7", (0, 3, 6, 9)),
    "o7": ("diminished7", (0, 3, 6, 9)),
    "m7b5": ("half_diminished7", (0, 3, 6, 10)),
    "ø7": ("half_diminished7", (0, 3, 6, 10)),
    "aug7": ("augmented7", (0, 4, 8, 10)),
    "+7": ("augmented7", (0, 4, 8, 10)),
    "7sus4": ("dominant7_sus4", (0, 5, 7, 10)),
    "7sus2": ("dominant7_sus2", (0, 2, 7, 10)),
    "7b9": ("dominant7_b9", (0, 4, 7, 10, 13)),
    "7#9": ("dominant7_s9", (0, 4, 7, 10, 15)),
    "7b5": ("dominant7_b5", (0, 4, 6, 10)),
    "7#5": ("dominant7_s5", (0, 4, 8, 10)),
    "7alt": ("dominant7_alt", (0, 4, 8, 10, 13, 15)),
    "add9": ("add9", (0, 4, 7, 14)),
    "madd9": ("minor_add9", (0, 3, 7, 14)),
    "9": ("dominant9", (0, 4, 7, 10, 14)),
    "maj9": ("major9", (0, 4, 7, 11, 14)),
    "M9": ("major9", (0, 4, 7, 11, 14)),
    "m9": ("minor9", (0, 3, 7, 10, 14)),
    "11": ("dominant11", (0, 4, 7, 10, 14, 17)),
    "m11": ("minor11", (0, 3, 7, 10, 14, 17)),
    "maj11": ("major11", (0, 4, 7, 11, 14, 17)),
    "13": ("dominant13", (0, 4, 7, 10, 14, 21)),
    "maj13": ("major13", (0, 4, 7, 11, 14, 21)),
    "m13": ("minor13", (0, 3, 7, 10, 14, 21)),
}

SCALES: dict[str, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "ionian": (0, 2, 4, 5, 7, 9, 11),
    "natural_minor": (0, 2, 3, 5, 7, 8, 10),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "melodic_minor": (0, 2, 3, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
    "pentatonic_major": (0, 2, 4, 7, 9),
    "pentatonic_minor": (0, 3, 5, 7, 10),
    "blues": (0, 3, 5, 6, 7, 10),
    "whole_tone": (0, 2, 4, 6, 8, 10),
    "diminished_hw": (0, 1, 3, 4, 6, 7, 9, 10),
    "diminished_wh": (0, 2, 3, 5, 6, 8, 9, 11),
}

ROMAN_MAJOR = ["I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII"]
ROMAN_MINOR = ["i", "bii", "ii", "biii", "iii", "iv", "#iv", "v", "bvi", "vi", "bvii", "vii"]
TRIAD_QUALITY_BY_INTERVALS = {
    (0, 4, 7): ("", "major"),
    (0, 3, 7): ("m", "minor"),
    (0, 3, 6): ("dim", "diminished"),
    (0, 4, 8): ("aug", "augmented"),
}
SEVENTH_QUALITY_BY_INTERVALS = {
    (0, 4, 7, 11): ("maj7", "major7"),
    (0, 4, 7, 10): ("7", "dominant7"),
    (0, 3, 7, 10): ("m7", "minor7"),
    (0, 3, 6, 10): ("m7b5", "half_diminished7"),
    (0, 3, 6, 9): ("dim7", "diminished7"),
    (0, 3, 7, 11): ("mMaj7", "minor_major7"),
    (0, 4, 8, 11): ("augMaj7", "augmented_major7"),
}
ABC_SHARP = ["C", "^C", "D", "^D", "E", "F", "^F", "G", "^G", "A", "^A", "B"]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_chord_symbol",
        "description": "Parse a chord symbol into root, quality, intervals, note names, MIDI pitches, and optional Roman numeral.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Chord symbol such as Cmaj7, F#m7b5, Bb13, or Dsus4/F#."},
                "octave": {"type": "integer", "description": "Base octave for MIDI pitches (default 4)."},
                "key": {"type": "string", "description": "Optional key (e.g. C, Am, Eb) for Roman numeral and function."},
                "prefer_flats": {"type": "boolean", "description": "Prefer flat enharmonic spelling."},
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "generate_scale_mode",
        "description": "Generate scale/mode notes, diatonic triads and seventh chords, and suggested chord progressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string", "description": "Tonic note name (e.g. C, D, F#, Bb)."},
                "mode": {"type": "string", "description": "Scale or mode name (default major)."},
                "prefer_flats": {"type": "boolean", "description": "Prefer flat spelling."},
            },
            "required": ["root"],
        },
    },
    {
        "name": "transpose_progression",
        "description": "Transpose a list of chords or a chord sheet string by semitones or from one key to another.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}, "description": "List of chord symbols."},
                "sheet": {"type": "string", "description": "Optional chord sheet text using [Chord] or | C | Am | bars."},
                "semitones": {"type": "integer", "description": "Semitone shift (negative or positive)."},
                "from_key": {"type": "string", "description": "Source key when transposing by key."},
                "to_key": {"type": "string", "description": "Target key when transposing by key."},
                "prefer_flats": {"type": "boolean", "description": "Override flat/sharp spelling."},
            },
        },
    },
    {
        "name": "score_voice_leading",
        "description": "Optimize chord voicings for smooth voice leading, flag parallel 5ths/8ths, and output event-track + ABC notation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}, "description": "Sequence of chord symbols."},
                "key": {"type": "string", "description": "Key signature for ABC output (default C)."},
                "bpm": {"type": "integer", "description": "Tempo in BPM (default 120)."},
                "beats_per_chord": {"type": "number", "description": "Duration per chord in beats (default 4)."},
                "base_octave": {"type": "integer", "description": "Center octave for upper voices (default 4)."},
            },
            "required": ["chords"],
        },
    },
]


def _normalize_note(note: str) -> str:
    cleaned = note.strip().replace("\u266f", "#").replace("\u266d", "b")
    match = re.fullmatch(r"([A-Ga-g])([#b]?)", cleaned)
    if not match:
        raise ValueError(f"Invalid note name: {note!r}")
    return match.group(1).upper() + match.group(2)


def _note_to_pc(note: str) -> int:
    norm = _normalize_note(note)
    if norm not in NOTE_TO_PC:
        raise ValueError(f"Unsupported note name: {note!r}")
    return NOTE_TO_PC[norm]


def _pc_to_name(pc: int, prefer_flats: bool = False) -> str:
    table = FLAT_NAMES if prefer_flats else SHARP_NAMES
    return table[pc % 12]


def _should_use_flats(key_or_note: str | None, override: bool | None = None) -> bool:
    if override is not None:
        return override
    if not key_or_note:
        return False
    norm = key_or_note.strip().replace("\u266d", "b")
    return norm in FLAT_KEYS or ("b" in norm and not norm.startswith("B")) or norm in {"Bb", "Bbm"}


def _split_chord_symbol(symbol: str) -> tuple[str, str, str | None]:
    cleaned = symbol.strip().replace("\u266f", "#").replace("\u266d", "b").replace("\u0394", "maj")
    if not cleaned:
        raise ValueError("Chord symbol cannot be empty.")
    bass_note: str | None = None
    core = cleaned
    if "/" in cleaned:
        parts = cleaned.split("/")
        if len(parts) == 2 and re.fullmatch(r"[A-Ga-g][#b]?", parts[1]):
            core, bass_note = parts[0], _normalize_note(parts[1])
    match = re.fullmatch(r"([A-Ga-g][#b]?)(.*)", core)
    if not match:
        raise ValueError(f"Invalid chord symbol: {symbol!r}")
    root = _normalize_note(match.group(1))
    suffix = match.group(2).strip()
    return root, suffix, bass_note


def _parse_quality_intervals(suffix: str) -> tuple[str, tuple[int, ...]]:
    if suffix in CHORD_QUALITIES:
        return CHORD_QUALITIES[suffix]
    normalized = suffix.replace("Maj", "maj").replace("min", "m")
    if normalized in CHORD_QUALITIES:
        return CHORD_QUALITIES[normalized]
    # Try additive parsing for common modifiers like m7b9, add11, #11, no5
    base_match = re.match(r"^(maj7|maj9|maj13|m7b5|dim7|aug7|m7|m9|m6|maj|dim|aug|sus4|sus2|m|7|6|9|11|13|5|)", normalized)
    if base_match:
        base_key = base_match.group(1)
        rest = normalized[len(base_key):]
        quality_name, base_intervals = CHORD_QUALITIES[base_key]
        intervals = list(base_intervals)
        tokens = re.findall(r"(add#?\d+|addb\d+|no\d+|b\d+|#\d+)", rest)
        if tokens and "".join(tokens) == rest:
            mod_map = {
                "b5": (7, 6), "#5": (7, 8),
                "b9": (None, 13), "#9": (None, 15), "add9": (None, 14),
                "#11": (None, 18), "add11": (None, 17), "b13": (None, 20), "add13": (None, 21),
            }
            for tok in tokens:
                if tok == "no5" and 7 in intervals:
                    intervals.remove(7)
                elif tok == "no3":
                    intervals = [iv for iv in intervals if iv not in (3, 4)]
                elif tok in mod_map:
                    old_val, new_val = mod_map[tok]
                    if old_val is not None and old_val in intervals:
                        intervals.remove(old_val)
                    if new_val not in intervals:
                        intervals.append(new_val)
                else:
                    raise ValueError(f"Unsupported chord modifier {tok!r} in {suffix!r}")
            intervals.sort()
            return f"{quality_name}_altered", tuple(intervals)
    raise ValueError(f"Unsupported chord quality suffix: {suffix!r}")


def _harmonic_function(degree_pc: int, is_minor_key: bool) -> str:
    if degree_pc in (0, 4, 9) and not is_minor_key:
        return "tonic"
    if degree_pc in (0, 3, 8) and is_minor_key:
        return "tonic"
    if degree_pc in (2, 5):
        return "subdominant"
    if degree_pc in (7, 11) or (is_minor_key and degree_pc in (7, 10)):
        return "dominant"
    return "chromatic"


def _compute_roman(root_pc: int, quality_name: str, key: str) -> tuple[str, str]:
    key_clean = key.strip()
    is_minor = key_clean.endswith("m") and not key_clean.endswith("dim")
    tonic_str = key_clean[:-1] if is_minor else key_clean
    tonic_pc = _note_to_pc(tonic_str)
    rel = (root_pc - tonic_pc) % 12
    minor_like = any(tag in quality_name for tag in ("minor", "diminished", "half_diminished"))
    numeral = (ROMAN_MINOR if minor_like else ROMAN_MAJOR)[rel]
    if "half_diminished" in quality_name:
        numeral += "ø7"
    elif "diminished7" in quality_name:
        numeral += "°7"
    elif "diminished" in quality_name:
        numeral += "°"
    elif "augmented" in quality_name:
        numeral += "+"
    elif "dominant7" in quality_name:
        numeral += "7"
    elif "major7" in quality_name:
        numeral += "maj7"
    elif "minor7" in quality_name:
        numeral += "7"
    func = _harmonic_function(rel, is_minor)
    return numeral, func


def parse_chord_symbol(
    symbol: str,
    octave: int = 4,
    key: str | None = None,
    prefer_flats: bool | None = None,
) -> dict[str, Any]:
    """Parse a chord symbol into structured theory metadata and MIDI pitches."""
    root, suffix, bass_note = _split_chord_symbol(symbol)
    use_flats = _should_use_flats(key or root, override=prefer_flats)
    root_pc = _note_to_pc(root)
    quality_name, intervals = _parse_quality_intervals(suffix)
    notes = [_pc_to_name(root_pc + iv, prefer_flats=use_flats) for iv in intervals]
    base_midi = (octave + 1) * 12 + root_pc
    midi_notes = [base_midi + iv for iv in intervals]
    bass = bass_note or root
    bass_pc = _note_to_pc(bass)
    inversion = 0
    pitch_classes = [(root_pc + iv) % 12 for iv in intervals]
    if bass_pc in pitch_classes:
        inversion = pitch_classes.index(bass_pc)
    result: dict[str, Any] = {
        "symbol": symbol.strip(),
        "root": root,
        "suffix": suffix,
        "quality": quality_name,
        "bass": bass,
        "is_slash_chord": bass_note is not None and bass_pc != root_pc,
        "inversion": inversion,
        "intervals": list(intervals),
        "notes": notes,
        "pitch_classes": pitch_classes,
        "midi_notes": midi_notes,
        "bass_midi": octave * 12 + bass_pc,
    }
    if key:
        roman, function = _compute_roman(root_pc, quality_name, key)
        result["key"] = key
        result["roman_numeral"] = roman
        result["function"] = function
    return result


def generate_scale_mode(
    root: str,
    mode: str = "major",
    prefer_flats: bool | None = None,
) -> dict[str, Any]:
    """Generate scale degrees, diatonic chords, and common progressions for a mode."""
    norm_root = _normalize_note(root)
    mode_key = mode.strip().lower().replace(" ", "_").replace("-", "_")
    if mode_key not in SCALES:
        raise ValueError(f"Unsupported mode {mode!r}. Supported: {', '.join(sorted(SCALES))}")
    root_pc = _note_to_pc(norm_root)
    use_flats = _should_use_flats(norm_root + ("m" if "minor" in mode_key or mode_key in {"dorian", "phrygian", "aeolian", "locrian"} else ""), prefer_flats)
    intervals = SCALES[mode_key]
    scale_pcs = [(root_pc + iv) % 12 for iv in intervals]
    scale_notes = [_pc_to_name(pc, prefer_flats=use_flats) for pc in scale_pcs]
    diatonic_triads: list[dict[str, Any]] = []
    diatonic_sevenths: list[dict[str, Any]] = []
    if len(intervals) == 7:
        for i in range(7):
            deg_pc = scale_pcs[i]
            deg_name = scale_notes[i]
            triad_pcs = [scale_pcs[(i + step) % 7] for step in (0, 2, 4)]
            triad_iv = tuple((pc - deg_pc) % 12 for pc in triad_pcs)
            triad_sfx, triad_qual = TRIAD_QUALITY_BY_INTERVALS.get(triad_iv, ("", "other"))
            roman = (ROMAN_MINOR if triad_qual in {"minor", "diminished"} else ROMAN_MAJOR)[(deg_pc - root_pc) % 12]
            if triad_qual == "diminished":
                roman += "°"
            elif triad_qual == "augmented":
                roman += "+"
            diatonic_triads.append(
                {
                    "degree": i + 1,
                    "roman": roman,
                    "symbol": f"{deg_name}{triad_sfx}",
                    "quality": triad_qual,
                    "notes": [_pc_to_name(pc, prefer_flats=use_flats) for pc in triad_pcs],
                }
            )
            sev_pcs = [scale_pcs[(i + step) % 7] for step in (0, 2, 4, 6)]
            sev_iv = tuple((pc - deg_pc) % 12 for pc in sev_pcs)
            sev_sfx, sev_qual = SEVENTH_QUALITY_BY_INTERVALS.get(sev_iv, ("7", "other"))
            diatonic_sevenths.append(
                {
                    "degree": i + 1,
                    "roman": f"{roman}{sev_sfx if sev_sfx in {'maj7', '7', 'dim7'} else ''}",
                    "symbol": f"{deg_name}{sev_sfx}",
                    "quality": sev_qual,
                    "notes": [_pc_to_name(pc, prefer_flats=use_flats) for pc in sev_pcs],
                }
            )
    suggested_progressions: list[dict[str, Any]] = []
    if len(diatonic_triads) == 7:
        presets = [
            ("Pop I-V-vi-IV", [0, 4, 5, 3]),
            ("Jazz ii-V-I", [1, 4, 0]),
            ("Circle vi-ii-V-I", [5, 1, 4, 0]),
            ("Modal Vamp i/I-IV", [0, 3, 0, 3]),
        ]
        for label, idxs in presets:
            suggested_progressions.append(
                {
                    "name": label,
                    "triads": [diatonic_triads[idx]["symbol"] for idx in idxs],
                    "sevenths": [diatonic_sevenths[idx]["symbol"] for idx in idxs],
                }
            )
    return {
        "root": norm_root,
        "mode": mode_key,
        "intervals": list(intervals),
        "notes": scale_notes,
        "diatonic_triads": diatonic_triads,
        "diatonic_sevenths": diatonic_sevenths,
        "suggested_progressions": suggested_progressions,
    }


def _transpose_single_chord(symbol: str, semitones: int, prefer_flats: bool) -> str:
    root, suffix, bass = _split_chord_symbol(symbol)
    new_root = _pc_to_name(_note_to_pc(root) + semitones, prefer_flats=prefer_flats)
    if bass is not None:
        new_bass = _pc_to_name(_note_to_pc(bass) + semitones, prefer_flats=prefer_flats)
        return f"{new_root}{suffix}/{new_bass}"
    return f"{new_root}{suffix}"


def _resolve_semitone_shift(semitones: int | None, from_key: str | None, to_key: str | None) -> tuple[int, bool]:
    if from_key and to_key:
        fk = from_key.strip()
        tk = to_key.strip()
        f_tonic = fk[:-1] if fk.endswith("m") and not fk.endswith("dim") else fk
        t_tonic = tk[:-1] if tk.endswith("m") and not tk.endswith("dim") else tk
        diff = (_note_to_pc(t_tonic) - _note_to_pc(f_tonic)) % 12
        if diff > 6:
            diff -= 12
        return diff, _should_use_flats(tk)
    if semitones is not None:
        return int(semitones), False
    raise ValueError("Provide either 'semitones' or both 'from_key' and 'to_key'.")


def transpose_progression(
    chords: list[str] | None = None,
    sheet: str | None = None,
    semitones: int | None = None,
    from_key: str | None = None,
    to_key: str | None = None,
    prefer_flats: bool | None = None,
) -> dict[str, Any]:
    """Transpose a chord list or chord-sheet text while preserving qualities and slash basses."""
    shift, key_flats = _resolve_semitone_shift(semitones, from_key, to_key)
    use_flats = key_flats if prefer_flats is None else prefer_flats
    out_chords: list[str] = []
    if chords is not None:
        out_chords = [_transpose_single_chord(ch, shift, use_flats) for ch in chords]
    out_sheet: str | None = None
    if sheet is not None:
        def _replace_bracket(match: re.Match[str]) -> str:
            token = match.group(1).strip()
            try:
                return f"[{_transpose_single_chord(token, shift, use_flats)}]"
            except ValueError:
                return match.group(0)

        if "[" in sheet and "]" in sheet:
            out_sheet = re.sub(r"\[([^\[\]]+)\]", _replace_bracket, sheet)
        else:
            def _replace_token(match: re.Match[str]) -> str:
                token = match.group(0)
                try:
                    return _transpose_single_chord(token, shift, use_flats)
                except ValueError:
                    return token

            out_sheet = re.sub(
                r"(?<![A-Za-z0-9#b])([A-G][#b]?(?:maj|min|dim|aug|sus|add|m|M)?[0-9a-z#b+\-ø]*(?:/[A-G][#b]?)?)(?![A-Za-z0-9])",
                _replace_token,
                sheet,
            )
    return {
        "semitones": shift,
        "from_key": from_key,
        "to_key": to_key,
        "prefer_flats": use_flats,
        "original_chords": chords or [],
        "transposed_chords": out_chords,
        "transposed_sheet": out_sheet,
    }


def _midi_to_note_name(midi: int, prefer_flats: bool = False) -> str:
    name = _pc_to_name(midi % 12, prefer_flats=prefer_flats)
    octave = (midi // 12) - 1
    return f"{name}{octave}"


def _midi_to_abc(midi: int) -> str:
    name = ABC_SHARP[midi % 12]
    octave = (midi // 12) - 1
    if octave >= 5:
        lower = name.lower()
        return lower + ("'" * (octave - 5))
    return name + ("," * max(0, 4 - octave))


def _nearest_midi_above(pc: int, target: int) -> int:
    candidates = [target + ((pc - target) % 12), target - ((target - pc) % 12)]
    return min(candidates, key=lambda n: abs(n - target))


def _pick_smooth_voicing(prev_upper: list[int], target_pcs: list[int], base_octave: int) -> list[int]:
    core_pcs = target_pcs[:3] if len(target_pcs) >= 3 else target_pcs
    if len(target_pcs) >= 4:
        core_pcs = target_pcs[:4]
    if not prev_upper:
        center = (base_octave + 1) * 12 + 4
        voicing = sorted(_nearest_midi_above(pc, center) for pc in core_pcs)
        return voicing
    if len(core_pcs) == len(prev_upper):
        best_voicing = prev_upper
        best_cost = 10**9
        for perm in permutations(core_pcs):
            cand = [_nearest_midi_above(pc, prev_upper[i]) for i, pc in enumerate(perm)]
            cost = sum(abs(cand[i] - prev_upper[i]) for i in range(len(cand)))
            spread_penalty = max(0, max(cand) - min(cand) - 19) * 2
            total = cost + spread_penalty
            if total < best_cost:
                best_cost = total
                best_voicing = cand
        return sorted(best_voicing)
    avg = round(sum(prev_upper) / len(prev_upper))
    return sorted(_nearest_midi_above(pc, avg) for pc in core_pcs)


def _detect_parallels(prev_voices: list[int], curr_voices: list[int]) -> list[str]:
    warnings: list[str] = []
    n = min(len(prev_voices), len(curr_voices))
    for i in range(n):
        for j in range(i + 1, n):
            diff_prev = (prev_voices[j] - prev_voices[i]) % 12
            diff_curr = (curr_voices[j] - curr_voices[i]) % 12
            if curr_voices[i] == prev_voices[i] or curr_voices[j] == prev_voices[j]:
                continue
            same_dir = (curr_voices[i] - prev_voices[i]) * (curr_voices[j] - prev_voices[j]) > 0
            if not same_dir:
                continue
            if diff_prev == 7 and diff_curr == 7:
                warnings.append(f"parallel_fifth(v{i + 1},v{j + 1})")
            elif diff_prev == 0 and diff_curr == 0:
                warnings.append(f"parallel_octave(v{i + 1},v{j + 1})")
    return warnings


def score_voice_leading(
    chords: list[str],
    key: str = "C",
    bpm: int = 120,
    beats_per_chord: float = 4.0,
    base_octave: int = 4,
) -> dict[str, Any]:
    """Build smooth voicings, score voice leading, emit event track and ABC notation."""
    if not chords:
        raise ValueError("Chord list cannot be empty.")
    if bpm <= 0 or beats_per_chord <= 0:
        raise ValueError("bpm and beats_per_chord must be positive.")
    use_flats = _should_use_flats(key)
    voicings: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    event_track: list[dict[str, Any]] = []
    abc_bars: list[str] = []
    prev_upper: list[int] = []
    prev_full: list[int] = []
    prev_pcs: set[int] = set()
    total_cost = 0
    total_warnings = 0

    for idx, symbol in enumerate(chords):
        parsed = parse_chord_symbol(symbol, octave=base_octave, key=key, prefer_flats=use_flats)
        upper = _pick_smooth_voicing(prev_upper, parsed["pitch_classes"], base_octave=base_octave)
        bass_midi = (base_octave) * 12 + _note_to_pc(parsed["bass"])
        while bass_midi >= min(upper):
            bass_midi -= 12
        full = [bass_midi] + upper
        start_beat = round(idx * beats_per_chord, 3)
        for pitch in full:
            event_track.append(
                {
                    "chord": symbol,
                    "start_beat": start_beat,
                    "duration_beats": beats_per_chord,
                    "midi": pitch,
                    "note": _midi_to_note_name(pitch, prefer_flats=use_flats),
                    "velocity": 82 if pitch == bass_midi else 70,
                }
            )
        abc_chord = "[" + "".join(_midi_to_abc(p) for p in full) + "]"
        dur_units = max(1, int(round(beats_per_chord)))
        abc_bars.append(f'"{symbol}"{abc_chord}{dur_units}')
        voicings.append(
            {
                "index": idx,
                "symbol": symbol,
                "roman_numeral": parsed.get("roman_numeral"),
                "function": parsed.get("function"),
                "midi_voicing": full,
                "note_voicing": [_midi_to_note_name(p, prefer_flats=use_flats) for p in full],
            }
        )
        curr_pcs = set(parsed["pitch_classes"])
        if prev_upper:
            cost = sum(abs(upper[i] - prev_upper[i]) for i in range(min(len(upper), len(prev_upper))))
            warnings = _detect_parallels(prev_full, full)
            common = [_pc_to_name(pc, prefer_flats=use_flats) for pc in sorted(prev_pcs & curr_pcs)]
            total_cost += cost
            total_warnings += len(warnings)
            transitions.append(
                {
                    "from": chords[idx - 1],
                    "to": symbol,
                    "semitone_motion": cost,
                    "common_tones": common,
                    "warnings": warnings,
                }
            )
        prev_upper = upper
        prev_full = full
        prev_pcs = curr_pcs

    avg_cost = round(total_cost / max(1, len(transitions)), 2) if transitions else 0.0
    smoothness_score = max(0, min(100, round(100 - avg_cost * 7 - total_warnings * 12)))
    abc_lines = [
        "X:1",
        f"T:Progression in {key}",
        "M:4/4",
        "L:1/4",
        f"Q:1/4={bpm}",
        f"K:{key}",
        " | ".join(abc_bars) + " |]",
    ]
    return {
        "key": key,
        "bpm": bpm,
        "beats_per_chord": beats_per_chord,
        "voicings": voicings,
        "transitions": transitions,
        "metrics": {
            "total_semitone_motion": total_cost,
            "average_motion_per_transition": avg_cost,
            "parallel_warnings": total_warnings,
            "smoothness_score": smoothness_score,
        },
        "event_track": event_track,
        "abc_notation": "\n".join(abc_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding music theory function."""
    args = arguments or {}
    if name == "parse_chord_symbol":
        return parse_chord_symbol(
            symbol=str(args["symbol"]),
            octave=int(args.get("octave", 4)),
            key=args.get("key"),
            prefer_flats=args.get("prefer_flats"),
        )
    if name == "generate_scale_mode":
        return generate_scale_mode(
            root=str(args["root"]),
            mode=str(args.get("mode", "major")),
            prefer_flats=args.get("prefer_flats"),
        )
    if name == "transpose_progression":
        return transpose_progression(
            chords=args.get("chords"),
            sheet=args.get("sheet"),
            semitones=args.get("semitones"),
            from_key=args.get("from_key"),
            to_key=args.get("to_key"),
            prefer_flats=args.get("prefer_flats"),
        )
    if name == "score_voice_leading":
        return score_voice_leading(
            chords=list(args["chords"]),
            key=str(args.get("key", "C")),
            bpm=int(args.get("bpm", 120)),
            beats_per_chord=float(args.get("beats_per_chord", 4.0)),
            base_octave=int(args.get("base_octave", 4)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Music Theory & Chord Progression Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(ns.args)
    result = handle_tool_call(ns.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
