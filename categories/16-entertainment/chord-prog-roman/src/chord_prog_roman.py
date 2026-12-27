"""Pure Python 3.12 stdlib Roman-numeral analyzer, cadence detector, and melody harmonizer."""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-chord-prog-roman"

NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
FLAT_MAJOR_KEYS = {5, 10, 3, 8, 1, 6}
FLAT_MINOR_KEYS = {2, 7, 0, 5, 10, 3}

MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)
MAJOR_ROMAN = ("I", "ii", "iii", "IV", "V", "vi", "vii°")
MINOR_ROMAN = ("i", "ii°", "III", "iv", "v", "VI", "VII")
DEGREE_ROMAN_UP = ("I", "II", "III", "IV", "V", "VI", "VII")

MAJOR_QUAL_EXPECT = ("maj", "min", "min", "maj", "maj", "min", "dim")
MINOR_QUAL_EXPECT = ("min", "dim", "maj", "min", "min", "maj", "maj")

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
    "maj6": (0, 4, 7, 9),
    "min6": (0, 3, 7, 9),
    "add9": (0, 2, 4, 7),
    "power": (0, 7),
}

MAJOR_DIATONIC_FUNCTIONS = ("T", "S", "T", "S", "D", "T", "D")
MINOR_DIATONIC_FUNCTIONS = ("T", "S", "T", "S", "D", "T", "S")

# Harmonic progression transition preferences (source degree -> target degree)
TRANSITION_BONUS: dict[tuple[int, int], float] = {
    (0, 3): 1.2, (0, 4): 1.4, (0, 5): 1.3, (0, 1): 1.1,
    (1, 4): 2.0, (1, 6): 1.3,
    (2, 5): 1.5, (2, 3): 1.2,
    (3, 4): 1.9, (3, 0): 1.4, (3, 1): 1.2,
    (4, 0): 2.2, (4, 5): 1.4,
    (5, 1): 1.8, (5, 3): 1.6, (5, 4): 1.2,
    (6, 0): 1.9, (6, 2): 1.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_progression",
        "description": "Parse chord symbols in an explicit or auto-detected key into Roman numerals, functions, and diatonic fit.",
        "inputSchema": {
            "type": "object",
            "required": ["chords"],
            "properties": {
                "chords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Chord symbols like ['Dm7', 'G7', 'Cmaj7'].",
                },
                "key": {"type": "string", "description": "Optional key such as 'C', 'Am', 'F#m', 'Bb'."},
            },
        },
    },
    {
        "name": "detect_cadences_and_modulations",
        "description": "Identify standard cadences (Authentic, Plagal, Half, Deceptive, ii-V-I, Andalusian) and key modulations.",
        "inputSchema": {
            "type": "object",
            "required": ["chords"],
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}},
                "key": {"type": "string"},
                "window_size": {"type": "integer", "minimum": 3, "maximum": 8, "default": 4},
            },
        },
    },
    {
        "name": "harmonize_melody",
        "description": "Suggest optimal diatonic chord harmonization for melody notes using dynamic programming.",
        "inputSchema": {
            "type": "object",
            "required": ["notes"],
            "properties": {
                "notes": {"type": "array", "items": {"type": "string"}},
                "key": {"type": "string", "default": "C"},
                "group_size": {"type": "integer", "minimum": 1, "maximum": 8, "default": 1},
                "use_sevenths": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "suggest_reharmonization",
        "description": "Propose tritone substitutions, relative swaps, secondary dominants, modal borrowings, and 7th extensions.",
        "inputSchema": {
            "type": "object",
            "required": ["chords"],
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}},
                "key": {"type": "string"},
            },
        },
    },
]


def _normalize_note(raw: str) -> tuple[str, int]:
    cleaned = raw.strip()
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(-?\d*)", cleaned)
    if not m:
        raise ValueError(f"Invalid note symbol: {raw!r}.")
    letter = m.group(1).upper()
    acc = m.group(2).replace("♯", "#").replace("♭", "b")
    name = letter + acc
    if name not in NOTE_TO_PC:
        raise ValueError(f"Unsupported note name: {name!r}.")
    return name, NOTE_TO_PC[name]


def _parse_key(key: str) -> tuple[int, str, str]:
    cleaned = key.strip()
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(?:\s*(m|min|minor|maj|major))?", cleaned, flags=re.IGNORECASE)
    if not m:
        raise ValueError(f"Invalid key signature: {key!r}.")
    root_name, pc = _normalize_note(m.group(1) + m.group(2))
    mode_raw = (m.group(3) or "").lower()
    mode = "minor" if mode_raw in {"m", "min", "minor"} else "major"
    display = f"{root_name}m" if mode == "minor" else root_name
    return pc, mode, display


def _spell_pc(pc: int, tonic_pc: int, mode: str) -> str:
    use_flat = tonic_pc in (FLAT_MINOR_KEYS if mode == "minor" else FLAT_MAJOR_KEYS)
    return (FLAT_NAMES if use_flat else SHARP_NAMES)[pc % 12]


def _parse_chord(symbol: str) -> dict[str, Any]:
    raw = symbol.strip()
    if not raw:
        raise ValueError("Empty chord symbol.")
    slash_part = None
    core = raw
    if "/" in raw:
        core, slash_part = raw.split("/", 1)
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(.*)", core.strip())
    if not m:
        raise ValueError(f"Cannot parse chord symbol: {symbol!r}.")
    root_name, root_pc = _normalize_note(m.group(1) + m.group(2))
    qual_raw = m.group(3).strip()
    q_low = qual_raw.lower()

    if q_low in {"", "maj", "major", "m_none"}:
        quality, base_family = "maj", "maj"
    elif q_low in {"m", "min", "minor", "-"}:
        quality, base_family = "min", "min"
    elif q_low in {"dim", "o", "°"}:
        quality, base_family = "dim", "dim"
    elif q_low in {"aug", "+"}:
        quality, base_family = "aug", "aug"
    elif q_low in {"sus2"}:
        quality, base_family = "sus2", "maj"
    elif q_low in {"sus4", "sus"}:
        quality, base_family = "sus4", "maj"
    elif q_low in {"maj7", "m7+", "Δ7", "Δ"} or qual_raw == "M7":
        quality, base_family = "maj7", "maj"
    elif q_low in {"7", "dom7", "9", "13", "7b9", "7#9"}:
        quality, base_family = "7", "maj"
    elif q_low in {"m7", "min7", "-7", "m9", "min9", "m11"}:
        quality, base_family = "min7", "min"
    elif q_low in {"m7b5", "min7b5", "ø", "ø7", "halfdim"}:
        quality, base_family = "m7b5", "dim"
    elif q_low in {"dim7", "o7", "°7"}:
        quality, base_family = "dim7", "dim"
    elif q_low in {"6", "maj6"}:
        quality, base_family = "maj6", "maj"
    elif q_low in {"m6", "min6"}:
        quality, base_family = "min6", "min"
    elif q_low in {"add9", "maj9"}:
        quality, base_family = "add9", "maj"
    elif q_low in {"5"}:
        quality, base_family = "power", "maj"
    else:
        raise ValueError(f"Unsupported chord quality {qual_raw!r} in {symbol!r}.")

    bass_name = root_name
    bass_pc = root_pc
    if slash_part:
        bass_name, bass_pc = _normalize_note(slash_part)

    intervals = CHORD_INTERVALS[quality]
    pcs = sorted({(root_pc + iv) % 12 for iv in intervals})
    return {
        "symbol": raw,
        "root": root_name,
        "root_pc": root_pc,
        "quality": quality,
        "base_family": base_family,
        "bass": bass_name,
        "bass_pc": bass_pc,
        "inversion": 0 if bass_pc == root_pc else -1,
        "pitch_classes": pcs,
    }


def _detect_best_key(parsed: list[dict[str, Any]]) -> tuple[int, str, str]:
    best_score = -1e9
    best = (0, "major", "C")
    for tonic_pc in range(12):
        for mode in ("major", "minor"):
            scale = MAJOR_SCALE if mode == "major" else MINOR_SCALE
            scale_set = {(tonic_pc + iv) % 12 for iv in scale}
            expect = MAJOR_QUAL_EXPECT if mode == "major" else MINOR_QUAL_EXPECT
            score = 0.25 if mode == "major" else 0.0
            for idx, chord in enumerate(parsed):
                in_scale_tones = sum(1 for pc in chord["pitch_classes"] if pc in scale_set)
                score += in_scale_tones * 1.5
                rel = (chord["root_pc"] - tonic_pc) % 12
                if rel in scale:
                    deg = scale.index(rel)
                    if chord["base_family"] == expect[deg]:
                        score += 2.2
                    elif mode == "minor" and deg == 4 and chord["base_family"] == "maj":
                        score += 2.0  # Harmonic minor V
                if idx == 0 and chord["root_pc"] == tonic_pc:
                    score += 1.8
                if idx == len(parsed) - 1 and chord["root_pc"] == tonic_pc:
                    score += 2.8
                if (
                    idx + 1 < len(parsed)
                    and chord["quality"] == "7"
                    and (chord["root_pc"] - tonic_pc) % 12 == 7
                    and parsed[idx + 1]["root_pc"] == tonic_pc
                ):
                    score += 2.5
            if score > best_score:
                best_score = score
                name = _spell_pc(tonic_pc, tonic_pc, mode) + ("m" if mode == "minor" else "")
                best = (tonic_pc, mode, name)
    return best


def _roman_for_chord(chord: dict[str, Any], tonic_pc: int, mode: str) -> dict[str, Any]:
    scale = MAJOR_SCALE if mode == "major" else MINOR_SCALE
    expect = MAJOR_QUAL_EXPECT if mode == "major" else MINOR_QUAL_EXPECT
    funcs = MAJOR_DIATONIC_FUNCTIONS if mode == "major" else MINOR_DIATONIC_FUNCTIONS
    rel = (chord["root_pc"] - tonic_pc) % 12
    qual = chord["quality"]
    fam = chord["base_family"]
    scale_set = {(tonic_pc + iv) % 12 for iv in scale}
    diatonic = False
    degree: int | None = None
    roman = ""
    function = "chromatic"
    borrowed = False
    secondary_of: str | None = None

    if rel in scale:
        degree = scale.index(rel)
        base_r = DEGREE_ROMAN_UP[degree]
        if fam == "min":
            roman = base_r.lower()
        elif fam == "dim":
            roman = base_r.lower() + ("ø" if qual == "m7b5" else "°")
        elif fam == "aug":
            roman = base_r + "+"
        else:
            roman = base_r
        if qual in {"7", "maj7", "min7", "dim7"}:
            roman += "7"
        elif qual in {"sus2", "sus4"}:
            roman += qual
        function = {"T": "tonic", "S": "subdominant", "D": "dominant"}[funcs[degree]]
        if fam == expect[degree] and all(pc in scale_set for pc in chord["pitch_classes"]):
            diatonic = True
        elif mode == "minor" and degree == 4 and fam == "maj":
            diatonic = True
            function = "dominant"
        elif mode == "major" and degree == 3 and fam == "min":
            borrowed = True
            function = "subdominant"
    else:
        # Chromatic root labeling (flat-degree style)
        flat_map = {1: "bII", 3: "bIII", 6: "bV", 8: "bVI", 10: "bVII"}
        base_r = flat_map.get(rel, f"#{rel}")
        if fam == "min":
            roman = base_r.lower()
        elif fam == "dim":
            roman = base_r.lower() + "°"
        else:
            roman = base_r
        if qual in {"7", "maj7", "min7"}:
            roman += "7"
        if mode == "major" and rel in {3, 8, 10} and fam == "maj":
            borrowed = True
            function = "borrowed_modal"

    # Check secondary dominant V/x
    if fam == "maj" and qual in {"maj", "7"} and rel != 7:
        target_rel = (rel + 5) % 12
        if target_rel in scale:
            t_deg = scale.index(target_rel)
            if t_deg != 0:
                t_label = (MAJOR_ROMAN if mode == "major" else MINOR_ROMAN)[t_deg]
                if "°" not in t_label:
                    secondary_of = t_label
                    if not diatonic:
                        roman = f"V7/{t_label}" if qual == "7" else f"V/{t_label}"
                        function = "secondary_dominant"

    inversion = "root"
    if chord["bass_pc"] != chord["root_pc"]:
        intervals = CHORD_INTERVALS[qual]
        for idx, iv in enumerate(intervals):
            if (chord["root_pc"] + iv) % 12 == chord["bass_pc"]:
                inversion = f"inv{idx}"
                break
        else:
            inversion = "slash_non_chord"

    return {
        "chord": chord["symbol"],
        "roman": roman,
        "degree": degree,
        "rel_semitones": rel,
        "function": function,
        "diatonic": diatonic,
        "borrowed": borrowed,
        "secondary_of": secondary_of,
        "inversion": inversion,
        "quality": qual,
        "pitch_classes": chord["pitch_classes"],
        "note_names": [_spell_pc(pc, tonic_pc, mode) for pc in chord["pitch_classes"]],
    }


def analyze_progression(chords: list[str], key: str | None = None) -> dict[str, Any]:
    """Analyze a chord sequence into Roman numerals, harmonic functions, and key fit."""
    if not isinstance(chords, list) or not chords:
        raise ValueError("chords must be a non-empty list of chord symbols.")
    parsed = [_parse_chord(c) for c in chords]
    if key:
        tonic_pc, mode, key_name = _parse_key(key)
        auto_detected = False
    else:
        tonic_pc, mode, key_name = _detect_best_key(parsed)
        auto_detected = True
    analysis = [_roman_for_chord(ch, tonic_pc, mode) for ch in parsed]
    diatonic_count = sum(1 for item in analysis if item["diatonic"])
    return {
        "key": key_name,
        "mode": mode,
        "auto_detected": auto_detected,
        "chord_count": len(analysis),
        "diatonic_ratio": round(diatonic_count / len(analysis), 4),
        "roman_progression": [item["roman"] for item in analysis],
        "analysis": analysis,
    }


def _base_roman(roman: str) -> str:
    return roman.replace("7", "").replace("sus4", "").replace("sus2", "")


def detect_cadences_and_modulations(
    chords: list[str],
    key: str | None = None,
    window_size: int = 4,
) -> dict[str, Any]:
    """Detect cadences, named progressions, and sliding-window key modulations."""
    if not (3 <= window_size <= 8):
        raise ValueError("window_size must be between 3 and 8.")
    info = analyze_progression(chords, key=key)
    items = info["analysis"]
    bases = [_base_roman(it["roman"]) for it in items]
    cadences: list[dict[str, Any]] = []

    for i in range(len(items) - 1):
        a, b = bases[i], bases[i + 1]
        pair_chords = [items[i]["chord"], items[i + 1]["chord"]]
        if a in {"V", "vii°"} and b in {"I", "i"}:
            cadences.append({"type": "authentic", "start": i, "end": i + 1, "romans": [items[i]["roman"], items[i + 1]["roman"]], "chords": pair_chords})
        elif a in {"IV", "iv"} and b in {"I", "i"}:
            cadences.append({"type": "plagal", "start": i, "end": i + 1, "romans": [items[i]["roman"], items[i + 1]["roman"]], "chords": pair_chords})
        elif a == "V" and b in {"vi", "VI"}:
            cadences.append({"type": "deceptive", "start": i, "end": i + 1, "romans": [items[i]["roman"], items[i + 1]["roman"]], "chords": pair_chords})
        elif b == "V" and a not in {"V", "I"}:
            cadences.append({"type": "half", "start": i, "end": i + 1, "romans": [items[i]["roman"], items[i + 1]["roman"]], "chords": pair_chords})

    patterns: list[dict[str, Any]] = []
    for i in range(len(items) - 2):
        tri = bases[i : i + 3]
        if tri in (["ii", "V", "I"], ["ii°", "V", "i"]):
            patterns.append({"name": "ii-V-I turnaround", "start": i, "end": i + 2, "chords": [x["chord"] for x in items[i : i + 3]]})
    for i in range(len(items) - 3):
        quad = bases[i : i + 4]
        if quad == ["i", "VII", "VI", "V"]:
            patterns.append({"name": "Andalusian cadence", "start": i, "end": i + 3, "chords": [x["chord"] for x in items[i : i + 4]]})
        elif quad == ["I", "V", "vi", "IV"]:
            patterns.append({"name": "Pop I-V-vi-IV axis", "start": i, "end": i + 3, "chords": [x["chord"] for x in items[i : i + 4]]})

    # Circle-of-fifths runs (root drops by 7 semitones = up by 5 semitones)
    parsed = [_parse_chord(c) for c in chords]
    run_start = 0
    fifth_runs: list[dict[str, Any]] = []
    for i in range(1, len(parsed)):
        diff = (parsed[i]["root_pc"] - parsed[i - 1]["root_pc"]) % 12
        if diff == 5:
            continue
        if i - run_start >= 3:
            fifth_runs.append({"start": run_start, "end": i - 1, "chords": chords[run_start:i]})
        run_start = i
    if len(parsed) - run_start >= 3:
        fifth_runs.append({"start": run_start, "end": len(parsed) - 1, "chords": chords[run_start:]})

    # Sliding-window modulation detection
    modulations: list[dict[str, Any]] = []
    prev_key = info["key"]
    if len(parsed) >= window_size + 1:
        for i in range(0, len(parsed) - window_size + 1):
            win = parsed[i : i + window_size]
            _, _, win_key = _detect_best_key(win)
            if win_key != prev_key:
                # Only report when window has strong internal fit
                win_fit = analyze_progression(chords[i : i + window_size], key=win_key)["diatonic_ratio"]
                if win_fit >= 0.75:
                    modulations.append({
                        "index": i,
                        "from_key": prev_key,
                        "to_key": win_key,
                        "window_chords": chords[i : i + window_size],
                        "window_diatonic_ratio": win_fit,
                    })
                    prev_key = win_key

    return {
        "key": info["key"],
        "cadences": cadences,
        "named_patterns": patterns,
        "circle_of_fifths_runs": fifth_runs,
        "modulations": modulations,
    }


def _build_diatonic_palette(tonic_pc: int, mode: str, use_sevenths: bool) -> list[dict[str, Any]]:
    scale = MAJOR_SCALE if mode == "major" else MINOR_SCALE
    quals_3 = MAJOR_QUAL_EXPECT if mode == "major" else MINOR_QUAL_EXPECT
    quals_7 = ("maj7", "min7", "min7", "maj7", "7", "min7", "m7b5") if mode == "major" else (
        "min7", "m7b5", "maj7", "min7", "7", "maj7", "7"
    )
    suffix_map = {
        "maj": "", "min": "m", "dim": "dim", "maj7": "maj7", "min7": "m7", "7": "7", "m7b5": "m7b5"
    }
    palette = []
    for deg in range(7):
        root_pc = (tonic_pc + scale[deg]) % 12
        qual = quals_7[deg] if use_sevenths else quals_3[deg]
        root_name = _spell_pc(root_pc, tonic_pc, mode)
        symbol = root_name + suffix_map[qual]
        pcs = {(root_pc + iv) % 12 for iv in CHORD_INTERVALS[qual]}
        roman = (MAJOR_ROMAN if mode == "major" else MINOR_ROMAN)[deg]
        palette.append({
            "degree": deg,
            "symbol": symbol,
            "roman": roman,
            "quality": qual,
            "root_pc": root_pc,
            "pitch_classes": pcs,
        })
    return palette


def harmonize_melody(
    notes: list[str],
    key: str = "C",
    group_size: int = 1,
    use_sevenths: bool = False,
) -> dict[str, Any]:
    """Use dynamic programming to suggest optimal diatonic chords for a melody."""
    if not isinstance(notes, list) or not notes:
        raise ValueError("notes must be a non-empty list of note names.")
    if not (1 <= group_size <= 8):
        raise ValueError("group_size must be between 1 and 8.")
    tonic_pc, mode, key_name = _parse_key(key)
    palette = _build_diatonic_palette(tonic_pc, mode, use_sevenths)
    parsed_notes = [_normalize_note(n) for n in notes]
    groups = [parsed_notes[i : i + group_size] for i in range(0, len(parsed_notes), group_size)]

    def local_score(grp: list[tuple[str, int]], chord: dict[str, Any], g_idx: int) -> float:
        score = 0.0
        for pos, (_, pc) in enumerate(grp):
            weight = 1.6 if pos == 0 else 1.0
            if pc in chord["pitch_classes"]:
                score += 3.0 * weight
                if pc == chord["root_pc"]:
                    score += 0.6
            else:
                score -= 1.2 * weight
        if g_idx == 0 and chord["degree"] == 0:
            score += 1.5
        if g_idx == len(groups) - 1 and chord["degree"] == 0:
            score += 2.2
        return score

    n_grp = len(groups)
    n_ch = len(palette)
    dp = [[0.0] * n_ch for _ in range(n_grp)]
    prev = [[-1] * n_ch for _ in range(n_grp)]

    for c in range(n_ch):
        dp[0][c] = local_score(groups[0], palette[c], 0)
    for g in range(1, n_grp):
        for c in range(n_ch):
            loc = local_score(groups[g], palette[c], g)
            best_val = -1e9
            best_p = 0
            for p in range(n_ch):
                trans = TRANSITION_BONUS.get((palette[p]["degree"], palette[c]["degree"]), 0.0)
                if p == c:
                    trans -= 0.4  # encourage modest harmonic movement
                cand = dp[g - 1][p] + trans + loc
                if cand > best_val:
                    best_val = cand
                    best_p = p
            dp[g][c] = best_val
            prev[g][c] = best_p

    last_best = max(range(n_ch), key=lambda c: dp[n_grp - 1][c])
    path = [0] * n_grp
    cur = last_best
    for g in range(n_grp - 1, -1, -1):
        path[g] = cur
        cur = prev[g][cur]

    segments = []
    for g, c_idx in enumerate(path):
        grp = groups[g]
        chosen = palette[c_idx]
        alts = sorted(
            palette,
            key=lambda ch: local_score(grp, ch, g),
            reverse=True,
        )[:3]
        coverage = sum(1 for _, pc in grp if pc in chosen["pitch_classes"]) / len(grp)
        segments.append({
            "segment": g,
            "notes": [name for name, _ in grp],
            "chord": chosen["symbol"],
            "roman": chosen["roman"],
            "coverage": round(coverage, 3),
            "alternatives": [a["symbol"] for a in alts],
        })

    return {
        "key": key_name,
        "group_size": group_size,
        "use_sevenths": use_sevenths,
        "progression": [s["chord"] for s in segments],
        "roman_progression": [s["roman"] for s in segments],
        "segments": segments,
        "total_score": round(dp[n_grp - 1][last_best], 3),
    }


def suggest_reharmonization(chords: list[str], key: str | None = None) -> dict[str, Any]:
    """Propose harmonic substitutions (tritone sub, relative, secondary dom, modal interchange)."""
    info = analyze_progression(chords, key=key)
    tonic_pc, mode, _ = _parse_key(info["key"])
    parsed = [_parse_chord(c) for c in chords]
    suggestions: list[dict[str, Any]] = []

    for i, (ch, an) in enumerate(zip(parsed, info["analysis"])):
        next_ch = parsed[i + 1] if i + 1 < len(parsed) else None
        # 1. Tritone substitution for dominant 7th chords (spelled with flats for bII7 resolution)
        if ch["quality"] == "7":
            sub_pc = (ch["root_pc"] + 6) % 12
            sub_name = FLAT_NAMES[sub_pc] + "7"
            suggestions.append({
                "index": i,
                "original": ch["symbol"],
                "replacement": sub_name,
                "technique": "tritone_substitution",
                "reason": f"Shares guide tones (3rd/7th) with {ch['symbol']} a tritone away.",
            })
        # 2. Relative minor / major swap
        if ch["quality"] in {"maj", "maj7"}:
            rel_pc = (ch["root_pc"] + 9) % 12
            rel_name = _spell_pc(rel_pc, tonic_pc, mode) + ("m7" if ch["quality"] == "maj7" else "m")
            suggestions.append({
                "index": i,
                "original": ch["symbol"],
                "replacement": rel_name,
                "technique": "relative_minor_swap",
                "reason": "Shares two core triad tones with a warmer minor color.",
            })
        elif ch["quality"] in {"min", "min7"}:
            rel_pc = (ch["root_pc"] + 3) % 12
            rel_name = _spell_pc(rel_pc, tonic_pc, mode) + ("maj7" if ch["quality"] == "min7" else "")
            suggestions.append({
                "index": i,
                "original": ch["symbol"],
                "replacement": rel_name,
                "technique": "relative_major_swap",
                "reason": "Brightens harmonic color while retaining common tones.",
            })
        # 3. Modal interchange IV -> iv or V -> bVII in major
        if mode == "major" and an["degree"] == 3 and ch["base_family"] == "maj":
            suggestions.append({
                "index": i,
                "original": ch["symbol"],
                "replacement": ch["root"] + "m6",
                "technique": "modal_interchange",
                "reason": "Borrows minor subdominant (iv) from parallel minor for bittersweet resolution.",
            })
        # 4. Secondary dominant leading into next chord
        if next_ch and (next_ch["root_pc"] - ch["root_pc"]) % 12 != 5 and next_ch["root_pc"] != tonic_pc:
            sec_pc = (next_ch["root_pc"] + 7) % 12
            if sec_pc != ch["root_pc"]:
                sec_name = _spell_pc(sec_pc, tonic_pc, mode) + "7"
                suggestions.append({
                    "index": i,
                    "original": ch["symbol"],
                    "replacement": sec_name,
                    "technique": "secondary_dominant",
                    "reason": f"Creates dominant pull (V7) directly into following {next_ch['symbol']}.",
                })
        # 5. Diatonic 7th extension for plain triads
        if ch["quality"] == "maj" and an["diatonic"]:
            ext = "7" if an["degree"] == 4 else "maj7"
            suggestions.append({
                "index": i,
                "original": ch["symbol"],
                "replacement": ch["root"] + ext,
                "technique": "seventh_extension",
                "reason": "Adds jazz/pop richness while staying strictly diatonic.",
            })

    return {
        "key": info["key"],
        "original_progression": chords,
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "analyze_progression":
        return analyze_progression(**args)
    if name == "detect_cadences_and_modulations":
        return detect_cadences_and_modulations(**args)
    if name == "harmonize_melody":
        return harmonize_melody(**args)
    if name == "suggest_reharmonization":
        return suggest_reharmonization(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Melody-to-Chord & Roman-Numeral Analyzer CLI")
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
