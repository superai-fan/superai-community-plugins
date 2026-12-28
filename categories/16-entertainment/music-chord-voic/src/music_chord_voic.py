"""Pure Python 3.12 stdlib piano/guitar chord voicing lab and zero-CDN SVG diagram renderer."""

from __future__ import annotations

import argparse
import html
import json
import re
from typing import Any

PLUGIN_ID = "superai-music-chord-voic"

NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
WHITE_PCS = {0, 2, 4, 5, 7, 9, 11}
GUITAR_OPEN_MIDI = (40, 45, 50, 55, 59, 64)  # E2 A2 D3 G3 B3 E4

CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "maj7": (0, 4, 7, 11),
    "7": (0, 4, 7, 10),
    "min7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10),
    "dim7": (0, 3, 6, 9),
    "sus4": (0, 5, 7),
}

OPEN_SHAPES: dict[str, list[int]] = {
    "C": [-1, 3, 2, 0, 1, 0],
    "D": [-1, -1, 0, 2, 3, 2],
    "E": [0, 2, 2, 1, 0, 0],
    "F": [1, 3, 3, 2, 1, 1],
    "G": [3, 2, 0, 0, 0, 3],
    "A": [-1, 0, 2, 2, 2, 0],
    "Am": [-1, 0, 2, 2, 1, 0],
    "Dm": [-1, -1, 0, 2, 3, 1],
    "Em": [0, 2, 2, 0, 0, 0],
    "G7": [3, 2, 0, 0, 0, 1],
    "C7": [-1, 3, 2, 3, 1, 0],
    "D7": [-1, -1, 0, 2, 1, 2],
    "E7": [0, 2, 0, 1, 0, 0],
    "A7": [-1, 0, 2, 0, 2, 0],
    "Cmaj7": [-1, 3, 2, 0, 0, 0],
    "Fmaj7": [-1, -1, 3, 2, 1, 0],
    "Am7": [-1, 0, 2, 0, 1, 0],
    "Dm7": [-1, -1, 0, 2, 1, 1],
    "Em7": [0, 2, 0, 0, 0, 0],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_voicings",
        "description": "Generate piano chord voicings (close, spread, drop2, shell, rootless_a, rootless_b) with span metrics.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {
                "chord": {"type": "string"},
                "octave": {"type": "integer", "minimum": 2, "maximum": 5, "default": 4},
            },
        },
    },
    {
        "name": "get_guitar_shapes",
        "description": "Get standard-tuning guitar chord shapes (frets, barre, fret span) with pitch verification.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {"chord": {"type": "string"}},
        },
    },
    {
        "name": "render_piano_svg",
        "description": "Render a standalone zero-CDN SVG piano keyboard highlighting a chord voicing.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {
                "chord": {"type": "string"},
                "style": {"type": "string", "default": "close"},
                "octave": {"type": "integer", "minimum": 2, "maximum": 5, "default": 4},
                "title": {"type": "string"},
            },
        },
    },
    {
        "name": "render_guitar_svg",
        "description": "Render a standalone zero-CDN SVG guitar chord diagram with fret dots and muted/open markers.",
        "inputSchema": {
            "type": "object",
            "required": ["chord"],
            "properties": {
                "chord": {"type": "string"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_chord(symbol: str) -> tuple[str, int, str, tuple[int, ...], bool]:
    raw = symbol.strip().split("/")[0].strip()
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(.*)", raw)
    if not m:
        raise ValueError(f"Cannot parse chord symbol: {symbol!r}.")
    root = m.group(1).upper() + m.group(2).replace("♯", "#").replace("♭", "b")
    if root not in NOTE_TO_PC:
        raise ValueError(f"Unsupported root note: {root!r}.")
    root_pc = NOTE_TO_PC[root]
    use_flats = "b" in root or root == "F"
    q = m.group(3).strip().lower()
    if q in {"", "maj"}:
        qual = "maj"
    elif q in {"m", "min", "-"}:
        qual = "min"
    elif q in {"dim", "°", "o"}:
        qual = "dim"
    elif q in {"aug", "+"}:
        qual = "aug"
    elif q in {"maj7", "Δ7"}:
        qual = "maj7"
    elif q in {"7", "dom7"}:
        qual = "7"
    elif q in {"m7", "min7", "-7"}:
        qual = "min7"
    elif q in {"m7b5", "ø", "ø7"}:
        qual = "m7b5"
    elif q in {"dim7", "°7", "o7"}:
        qual = "dim7"
    elif q in {"sus4", "sus"}:
        qual = "sus4"
    else:
        raise ValueError(f"Unsupported chord quality {m.group(3)!r} in {symbol!r}.")
    return root, root_pc, qual, CHORD_INTERVALS[qual], use_flats


def _midi_name(midi: int, use_flats: bool) -> str:
    names = FLAT_NAMES if use_flats else SHARP_NAMES
    return f"{names[midi % 12]}{(midi // 12) - 1}"


def _build_voicing_map(root_pc: int, qual: str, intervals: tuple[int, ...], octave: int) -> dict[str, list[int]]:
    base = (octave + 1) * 12 + root_pc
    close = [base + iv for iv in intervals]
    spread = [close[0]] + ([close[2], close[1] + 12] if len(close) >= 3 else []) + ([close[3] + 12] if len(close) >= 4 else [])
    spread.sort()
    voicings: dict[str, list[int]] = {
        "close": close,
        "spread": spread,
    }
    if len(close) >= 4:
        drop2 = close[:]
        drop2[-2] -= 12
        voicings["drop2"] = sorted(drop2)
        shell = [close[0], close[1], close[3]]
        voicings["shell"] = shell
        # Bill Evans-style rootless Type A (3-5-7-9) and Type B (7-9-3-5)
        ninth = base + 14
        third, fifth, seventh = close[1], close[2], close[3]
        voicings["rootless_a"] = sorted([third, fifth, seventh, ninth])
        voicings["rootless_b"] = sorted([seventh - 12, ninth - 12, third, fifth])
    elif len(close) == 3:
        # Add octave doubling for drop2-like open feel
        open_3 = [close[0], close[2], close[1] + 12]
        voicings["drop2"] = sorted(open_3)
        voicings["shell"] = [close[0], close[1]]
    return voicings


def _comfort_label(span: int) -> str:
    if span <= 12:
        return "one_hand_easy"
    if span <= 14:
        return "one_hand_stretch"
    return "two_hands"


def generate_voicings(chord: str, octave: int = 4) -> dict[str, Any]:
    """Generate named piano voicings with MIDI notes and span comfort scores."""
    if not (2 <= octave <= 5):
        raise ValueError("octave must be between 2 and 5.")
    _, root_pc, qual, intervals, use_flats = _parse_chord(chord)
    vmap = _build_voicing_map(root_pc, qual, intervals, octave)
    out = {}
    for style, midis in vmap.items():
        span = midis[-1] - midis[0] if midis else 0
        out[style] = {
            "midi": midis,
            "notes": [_midi_name(m, use_flats) for m in midis],
            "span_semitones": span,
            "playability": _comfort_label(span),
        }
    return {
        "chord": chord,
        "quality": qual,
        "octave": octave,
        "voicing_count": len(out),
        "voicings": out,
    }


def _find_barre_fallback(root_pc: int, qual: str) -> list[int]:
    # E-shape barre on string 6 (E2=40)
    fret = (root_pc - 4) % 12
    if fret == 0:
        fret = 12
    if qual == "min":
        return [fret, fret + 2, fret + 2, fret, fret, fret]
    if qual == "7":
        return [fret, fret + 2, fret, fret + 1, fret, fret]
    if qual == "min7":
        return [fret, fret + 2, fret, fret, fret, fret]
    return [fret, fret + 2, fret + 2, fret + 1, fret, fret]


def get_guitar_shapes(chord: str) -> dict[str, Any]:
    """Return playable standard-tuning guitar chord shapes and pitch verification."""
    root, root_pc, qual, intervals, use_flats = _parse_chord(chord)
    canonical_suffix = {
        "maj": "", "min": "m", "maj7": "maj7", "7": "7", "min7": "m7",
    }.get(qual, qual)
    key = root + canonical_suffix
    frets = OPEN_SHAPES.get(key) or _find_barre_fallback(root_pc, qual)
    source = "open_library" if key in OPEN_SHAPES else "e_shape_barre"
    sounding = [
        _midi_name(open_m + f, use_flats)
        for open_m, f in zip(GUITAR_OPEN_MIDI, frets)
        if f >= 0
    ]
    fretted = [f for f in frets if f > 0]
    span = (max(fretted) - min(fretted)) if fretted else 0
    base_fret = min(fretted) if (fretted and max(fretted) > 4) else 1
    return {
        "chord": chord,
        "source": source,
        "frets": frets,
        "base_fret": base_fret,
        "fret_span": span,
        "sounding_notes": sounding,
        "target_pitch_classes": sorted({(root_pc + iv) % 12 for iv in intervals}),
        "playable": span <= 4,
    }


def render_piano_svg(
    chord: str,
    style: str = "close",
    octave: int = 4,
    title: str | None = None,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG piano keyboard highlighting a voicing."""
    info = generate_voicings(chord, octave=octave)
    if style not in info["voicings"]:
        raise ValueError(f"Unknown style {style!r}. Available: {sorted(info['voicings'])}.")
    midis = info["voicings"][style]["midi"]
    active = set(midis)
    lo_midi = (min(midis) // 12) * 12
    hi_midi = max(lo_midi + 24, ((max(midis) // 12) + 1) * 12)
    white_keys = [m for m in range(lo_midi, hi_midi) if (m % 12) in WHITE_PCS]
    kw, kh = 28, 120
    pad = 20
    w = len(white_keys) * kw + pad * 2
    h = kh + 66
    heading = title or f"{chord} ({style})"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#0f172a" rx="10"/>',
        f'<text x="{w // 2}" y="24" text-anchor="middle" fill="#f8fafc" font-family="sans-serif" font-size="14" font-weight="bold">{html.escape(heading)}</text>',
    ]
    white_x: dict[int, int] = {}
    for idx, m in enumerate(white_keys):
        x = pad + idx * kw
        white_x[m] = x
        fill = "#38bdf8" if m in active else "#f8fafc"
        parts.append(f'<rect x="{x}" y="38" width="{kw}" height="{kh}" fill="{fill}" stroke="#334155" stroke-width="1.2" rx="2"/>')
        if m in active:
            parts.append(f'<text x="{x + kw // 2}" y="{38 + kh - 10}" text-anchor="middle" fill="#0f172a" font-family="sans-serif" font-size="10" font-weight="bold">{SHARP_NAMES[m % 12]}</text>')
    bw, bh = 18, 74
    for m in range(lo_midi, hi_midi):
        if (m % 12) in WHITE_PCS:
            continue
        left_w = white_x.get(m - 1)
        if left_w is None:
            continue
        bx = left_w + kw - bw // 2
        fill = "#f43f5e" if m in active else "#1e293b"
        parts.append(f'<rect x="{bx}" y="38" width="{bw}" height="{bh}" fill="{fill}" stroke="#0f172a" stroke-width="1" rx="2"/>')
    parts.append("</svg>")
    return {
        "chord": chord,
        "style": style,
        "notes": info["voicings"][style]["notes"],
        "svg": "\n".join(parts),
    }


def render_guitar_svg(chord: str, title: str | None = None) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG guitar chord diagram."""
    shape = get_guitar_shapes(chord)
    frets = shape["frets"]
    base = shape["base_fret"]
    w, h = 210, 240
    ox, oy = 40, 62
    sx, sy = 26, 30
    heading = title or f"{chord} (Guitar)"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff" stroke="#cbd5e1" rx="10"/>',
        f'<text x="{w // 2}" y="28" text-anchor="middle" fill="#0f172a" font-family="sans-serif" font-size="16" font-weight="bold">{html.escape(heading)}</text>',
    ]
    if base > 1:
        parts.append(f'<text x="{ox - 16}" y="{oy + 20}" text-anchor="middle" fill="#334155" font-family="monospace" font-size="12">{base}fr</text>')
    for i in range(6):
        x = ox + i * sx
        parts.append(f'<line x1="{x}" y1="{oy}" x2="{x}" y2="{oy + 5 * sy}" stroke="#475569" stroke-width="1.5"/>')
    for f in range(6):
        y = oy + f * sy
        sw = 4 if (f == 0 and base == 1) else 1.5
        parts.append(f'<line x1="{ox}" y1="{y}" x2="{ox + 5 * sx}" y2="{y}" stroke="#0f172a" stroke-width="{sw}"/>')
    for s_idx, fret in enumerate(frets):
        cx = ox + s_idx * sx
        if fret < 0:
            parts.append(f'<text x="{cx}" y="{oy - 10}" text-anchor="middle" fill="#dc2626" font-family="sans-serif" font-size="13" font-weight="bold">X</text>')
        elif fret == 0:
            parts.append(f'<circle cx="{cx}" cy="{oy - 13}" r="5" fill="none" stroke="#0f172a" stroke-width="1.8"/>')
        else:
            rel = fret - base + 1
            if 1 <= rel <= 5:
                cy = oy + rel * sy - sy // 2
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="9" fill="#0284c7" stroke="#0f172a" stroke-width="1"/>')
    parts.append("</svg>")
    return {
        "chord": chord,
        "frets": frets,
        "base_fret": base,
        "svg": "\n".join(parts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "generate_voicings":
        return generate_voicings(**args)
    if name == "get_guitar_shapes":
        return get_guitar_shapes(**args)
    if name == "render_piano_svg":
        return render_piano_svg(**args)
    if name == "render_guitar_svg":
        return render_guitar_svg(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Piano & Guitar Chord Voicing SVG Lab CLI")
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
