"""Pure-Python guitar capo optimizer, alternate-tuning fretboard mapper, ASCII tab box, and SVG chord exporter."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chord-ear-transp"

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_PC: dict[str, int] = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5,
    "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}

TUNINGS: dict[str, list[str]] = {
    "standard": ["E", "A", "D", "G", "B", "E"],
    "drop_d": ["D", "A", "D", "G", "B", "E"],
    "dadgad": ["D", "A", "D", "G", "A", "D"],
    "open_g": ["D", "G", "D", "G", "B", "D"],
}

# Frets from low string (6th) to high string (1st); -1 means muted.
OPEN_CHORD_SHAPES: dict[str, list[int]] = {
    "C": [-1, 3, 2, 0, 1, 0],
    "D": [-1, -1, 0, 2, 3, 2],
    "Dm": [-1, -1, 0, 2, 3, 1],
    "E": [0, 2, 2, 1, 0, 0],
    "Em": [0, 2, 2, 0, 0, 0],
    "F": [1, 3, 3, 2, 1, 1],
    "G": [3, 2, 0, 0, 0, 3],
    "A": [-1, 0, 2, 2, 2, 0],
    "Am": [-1, 0, 2, 2, 1, 0],
    "A7": [-1, 0, 2, 0, 2, 0],
    "C7": [-1, 3, 2, 3, 1, 0],
    "D7": [-1, -1, 0, 2, 1, 2],
    "E7": [0, 2, 0, 1, 0, 0],
    "Em7": [0, 2, 0, 0, 0, 0],
    "G7": [3, 2, 0, 0, 0, 1],
    "Am7": [-1, 0, 2, 0, 1, 0],
    "B7": [-1, 2, 1, 2, 0, 2],
}

OPEN_FRIENDLY = {"C", "D", "Dm", "E", "Em", "G", "A", "Am", "A7", "C7", "D7", "E7", "Em7", "G7", "Am7"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "recommend_capo",
        "description": "Rank capo positions (0..max_capo) to maximize easy open-chord shapes for a progression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chords": {"type": "array", "items": {"type": "string"}, "description": "Sounding chord progression."},
                "max_capo": {"type": "integer", "description": "Maximum capo fret to search (default 9)."},
            },
            "required": ["chords"],
        },
    },
    {
        "name": "map_fretboard_notes",
        "description": "Map target notes across frets 0..max_fret for standard, drop_d, dadgad, or open_g tunings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "array", "items": {"type": "string"}, "description": "Pitch names to highlight."},
                "tuning": {"type": "string", "enum": list(TUNINGS.keys()), "description": "Guitar tuning preset."},
                "max_fret": {"type": "integer", "description": "Highest fret to display (default 12)."},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "render_chord_box",
        "description": "Render a guitar chord fingering as an ASCII box diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chord": {"type": "string", "description": "Chord name (e.g. C, G, Am, D7)."},
                "frets": {"type": "array", "items": {"type": "integer"}, "description": "Optional custom 6-string fret list (-1 muted)."},
            },
            "required": ["chord"],
        },
    },
    {
        "name": "export_chord_svg",
        "description": "Export a crisp standalone zero-CDN SVG guitar chord diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chord": {"type": "string"},
                "frets": {"type": "array", "items": {"type": "integer"}},
                "width": {"type": "integer", "description": "SVG width in px (default 180)."},
            },
            "required": ["chord"],
        },
    },
]


def _split_chord(symbol: str) -> tuple[str, str]:
    cleaned = symbol.strip().replace("♯", "#").replace("♭", "b")
    match = re.fullmatch(r"([A-Ga-g][#b]?)(.*)", cleaned)
    if not match:
        raise ValueError(f"Invalid chord symbol: {symbol!r}")
    root = match.group(1)[0].upper() + match.group(1)[1:]
    if root not in NOTE_PC:
        raise ValueError(f"Unknown root note: {root!r}")
    return root, match.group(2)


def recommend_capo(chords: list[str], max_capo: int = 9) -> dict[str, Any]:
    """Rank capo fret positions maximizing easy open-chord shapes."""
    if not chords:
        raise ValueError("chords list cannot be empty.")
    if max_capo < 0 or max_capo > 11:
        raise ValueError("max_capo must be between 0 and 11.")
    parsed = [_split_chord(ch) for ch in chords]
    candidates: list[dict[str, Any]] = []

    for capo in range(0, max_capo + 1):
        shapes: list[str] = []
        easy_count = 0
        barre_penalty = 0
        for root, suffix in parsed:
            shape_root = SHARP_NAMES[(NOTE_PC[root] - capo) % 12]
            shape = f"{shape_root}{suffix}"
            shapes.append(shape)
            if shape in OPEN_FRIENDLY:
                easy_count += 1
            elif suffix in ("", "m", "7", "m7") and shape_root in ("C#", "D#", "F#", "G#", "A#", "B", "F"):
                barre_penalty += 1
        score = easy_count * 10 - barre_penalty * 3 - capo * 0.2
        candidates.append(
            {
                "capo_fret": capo,
                "play_shapes": shapes,
                "easy_open_count": easy_count,
                "total_chords": len(chords),
                "score": round(score, 2),
            }
        )
    candidates.sort(key=lambda r: (-r["score"], r["capo_fret"]))
    return {
        "sounding_chords": chords,
        "best_capo": candidates[0]["capo_fret"],
        "best_shapes": candidates[0]["play_shapes"],
        "options": candidates[:5],
    }


def map_fretboard_notes(
    notes: list[str],
    tuning: str = "standard",
    max_fret: int = 12,
) -> dict[str, Any]:
    """Map target pitch classes across guitar strings and frets."""
    if not notes:
        raise ValueError("notes list cannot be empty.")
    t_key = tuning.strip().lower()
    if t_key not in TUNINGS:
        raise ValueError(f"Unsupported tuning {tuning!r}. Choose from {sorted(TUNINGS)}.")
    if max_fret < 3 or max_fret > 24:
        raise ValueError("max_fret must be between 3 and 24.")
    target_pcs = {NOTE_PC[_split_chord(n)[0]] for n in notes}
    strings_open = TUNINGS[t_key]
    fret_header = "    " + " ".join(f"{f:2d}" for f in range(max_fret + 1))
    ascii_lines = [fret_header]
    string_maps: list[dict[str, Any]] = []

    # Render high string (1st) at top down to low string (6th).
    for idx in range(len(strings_open) - 1, -1, -1):
        open_note = strings_open[idx]
        open_pc = NOTE_PC[open_note]
        hits: list[dict[str, Any]] = []
        cells: list[str] = []
        for fret in range(max_fret + 1):
            pc = (open_pc + fret) % 12
            if pc in target_pcs:
                nname = SHARP_NAMES[pc]
                cells.append(f"{nname:>2}")
                hits.append({"fret": fret, "note": nname})
            else:
                cells.append(" -")
        ascii_lines.append(f"{open_note:>2} |" + " ".join(cells))
        string_maps.append({"string_number": len(strings_open) - idx, "open_note": open_note, "hits": hits})

    return {
        "tuning": t_key,
        "open_strings": strings_open,
        "max_fret": max_fret,
        "target_notes": notes,
        "strings": string_maps,
        "ascii_fretboard": "\n".join(ascii_lines),
    }


def _resolve_frets(chord: str, frets: list[int] | None) -> list[int]:
    if frets is not None:
        if len(frets) != 6 or any(f < -1 or f > 20 for f in frets):
            raise ValueError("frets must be a list of 6 integers in [-1, 20].")
        return [int(f) for f in frets]
    key = chord.strip()
    if key not in OPEN_CHORD_SHAPES:
        raise ValueError(f"Chord {chord!r} not in built-in library; provide explicit frets.")
    return OPEN_CHORD_SHAPES[key][:]


def render_chord_box(chord: str, frets: list[int] | None = None) -> dict[str, Any]:
    """Render an ASCII guitar chord diagram from built-in or explicit 6-string frets."""
    f_list = _resolve_frets(chord, frets)
    pos_frets = [f for f in f_list if f > 0]
    base_fret = 1 if (not pos_frets or max(pos_frets) <= 4) else min(pos_frets)
    top_marks = " ".join("X" if f == -1 else ("O" if f == 0 else " ") for f in f_list)
    lines = [f"  {chord}", f"  {top_marks}"]
    lines.append("  " + ("=" * 11 if base_fret == 1 else "-" * 11))
    for fret in range(base_fret, base_fret + 4):
        row = " ".join("●" if f == fret else "|" for f in f_list)
        label = f"{fret}" if (fret == base_fret and base_fret > 1) else " "
        lines.append(f"{label} {row}")
        lines.append("  -----------")
    lines.append("  E A D G B E")
    return {
        "chord": chord,
        "frets": f_list,
        "base_fret": base_fret,
        "ascii_box": "\n".join(lines),
    }


def export_chord_svg(
    chord: str,
    frets: list[int] | None = None,
    width: int = 180,
) -> dict[str, Any]:
    """Export a standalone zero-CDN SVG guitar chord diagram."""
    f_list = _resolve_frets(chord, frets)
    pos_frets = [f for f in f_list if f > 0]
    base_fret = 1 if (not pos_frets or max(pos_frets) <= 4) else min(pos_frets)
    height = int(width * 1.25)
    pad_x = width * 0.18
    pad_top = height * 0.24
    grid_w = width - 2 * pad_x
    grid_h = height * 0.62
    dx = grid_w / 5.0
    dy = grid_h / 4.0

    parts = [f'<rect width="{width}" height="{height}" rx="10" fill="#ffffff" stroke="#cbd5e1"/>']
    parts.append(f'<text x="{width / 2:.1f}" y="{height * 0.12:.1f}" font-family="sans-serif" font-size="20" font-weight="700" text-anchor="middle" fill="#0f172a">{html.escape(chord)}</text>')
    # Horizontal fret bars.
    for r in range(5):
        y = pad_top + r * dy
        sw = 4.0 if (r == 0 and base_fret == 1) else 1.5
        parts.append(f'<line x1="{pad_x:.1f}" y1="{y:.1f}" x2="{pad_x + grid_w:.1f}" y2="{y:.1f}" stroke="#334155" stroke-width="{sw}"/>')
    # Vertical strings.
    for s in range(6):
        x = pad_x + s * dx
        parts.append(f'<line x1="{x:.1f}" y1="{pad_top:.1f}" x2="{x:.1f}" y2="{pad_top + grid_h:.1f}" stroke="#475569" stroke-width="1.5"/>')
    # Dots and X/O markers.
    for s, f in enumerate(f_list):
        x = pad_x + s * dx
        if f == -1:
            parts.append(f'<text x="{x:.1f}" y="{pad_top - 8:.1f}" font-family="sans-serif" font-size="13" text-anchor="middle" fill="#dc2626">X</text>')
        elif f == 0:
            parts.append(f'<circle cx="{x:.1f}" cy="{pad_top - 12:.1f}" r="5" fill="none" stroke="#334155" stroke-width="1.8"/>')
        elif base_fret <= f < base_fret + 4:
            cy = pad_top + (f - base_fret + 0.5) * dy
            parts.append(f'<circle cx="{x:.1f}" cy="{cy:.1f}" r="{min(dx, dy) * 0.30:.1f}" fill="#2563eb"/>')

    label = html.escape(f"Guitar chord diagram for {chord}", quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"chord": chord, "frets": f_list, "base_fret": base_fret, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding guitar voicing function."""
    args = arguments or {}
    if name == "recommend_capo":
        return recommend_capo(chords=list(args["chords"]), max_capo=int(args.get("max_capo", 9)))
    if name == "map_fretboard_notes":
        return map_fretboard_notes(
            notes=list(args["notes"]),
            tuning=str(args.get("tuning", "standard")),
            max_fret=int(args.get("max_fret", 12)),
        )
    if name == "render_chord_box":
        return render_chord_box(chord=str(args["chord"]), frets=args.get("frets"))
    if name == "export_chord_svg":
        return export_chord_svg(
            chord=str(args["chord"]),
            frets=args.get("frets"),
            width=int(args.get("width", 180)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capo, Guitar Tab & Fretboard Voicing Lab CLI")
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
