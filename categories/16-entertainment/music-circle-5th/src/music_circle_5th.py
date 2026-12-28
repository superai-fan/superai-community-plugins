"""Pure Python 3.12 stdlib Circle of Fifths, key-distance, modulation, and SVG wheel lab."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
from typing import Any

PLUGIN_ID = "superai-music-circle-5th"

CIRCLE_MAJOR: tuple[str, ...] = ("C", "G", "D", "A", "E", "B", "F#", "Db", "Ab", "Eb", "Bb", "F")
CIRCLE_MINOR: tuple[str, ...] = ("Am", "Em", "Bm", "F#m", "C#m", "G#m", "D#m", "Bbm", "Fm", "Cm", "Gm", "Dm")
SIGNATURE_COUNTS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6, -5, -4, -3, -2, -1)
SHARP_ORDER = ("F#", "C#", "G#", "D#", "A#", "E#", "B#")
FLAT_ORDER = ("Bb", "Eb", "Ab", "Db", "Gb", "Cb", "Fb")

NOTE_TO_PC: dict[str, int] = {
    "C": 0, "B#": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7,
    "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)
MAJOR_QUAL = ("", "m", "m", "", "", "m", "dim")
MINOR_QUAL = ("m", "dim", "", "m", "m", "", "")
MAJOR_PC_TO_INDEX: dict[int, int] = {NOTE_TO_PC[k]: i for i, k in enumerate(CIRCLE_MAJOR)}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_key",
        "description": "Inspect key signature, accidentals, relative/parallel keys, fifths neighbors, and diatonic triads.",
        "inputSchema": {
            "type": "object",
            "required": ["key"],
            "properties": {"key": {"type": "string"}},
        },
    },
    {
        "name": "compute_key_distance",
        "description": "Compute Circle-of-Fifths distance, shared pitch classes, and common pivot chords between two keys.",
        "inputSchema": {
            "type": "object",
            "required": ["from_key", "to_key"],
            "properties": {
                "from_key": {"type": "string"},
                "to_key": {"type": "string"},
            },
        },
    },
    {
        "name": "find_modulation_path",
        "description": "Suggest pivot-chord, secondary-dominant, and stepped Circle-of-Fifths modulation paths.",
        "inputSchema": {
            "type": "object",
            "required": ["from_key", "to_key"],
            "properties": {
                "from_key": {"type": "string"},
                "to_key": {"type": "string"},
            },
        },
    },
    {
        "name": "render_circle_svg",
        "description": "Render a standalone zero-CDN SVG Circle-of-Fifths wheel highlighting optional keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "highlight_from": {"type": "string"},
                "highlight_to": {"type": "string"},
                "title": {"type": "string", "default": "Circle of Fifths"},
            },
        },
    },
]


def _parse_key(raw: str) -> tuple[int, str, int]:
    """Return (tonic_pc, mode, circle_index)."""
    cleaned = raw.strip()
    m = re.fullmatch(r"([A-Ga-g])([#b♯♭]?)(?:\s*(m|min|minor|maj|major))?", cleaned, flags=re.IGNORECASE)
    if not m:
        raise ValueError(f"Invalid key signature: {raw!r}.")
    root = m.group(1).upper() + m.group(2).replace("♯", "#").replace("♭", "b")
    if root not in NOTE_TO_PC:
        raise ValueError(f"Unsupported key root: {root!r}.")
    pc = NOTE_TO_PC[root]
    mode_raw = (m.group(3) or "").lower()
    mode = "minor" if mode_raw in {"m", "min", "minor"} else "major"
    rel_maj_pc = (pc + 3) % 12 if mode == "minor" else pc
    idx = MAJOR_PC_TO_INDEX[rel_maj_pc]
    return pc, mode, idx


def _spell(pc: int, use_flats: bool) -> str:
    return (FLAT_NAMES if use_flats else SHARP_NAMES)[pc % 12]


def _key_label(idx: int, mode: str) -> str:
    return CIRCLE_MINOR[idx % 12] if mode == "minor" else CIRCLE_MAJOR[idx % 12]


def _diatonic_triads(pc: int, mode: str, use_flats: bool) -> list[dict[str, Any]]:
    scale = MAJOR_SCALE if mode == "major" else MINOR_SCALE
    quals = MAJOR_QUAL if mode == "major" else MINOR_QUAL
    out = []
    for deg, (iv, q) in enumerate(zip(scale, quals), start=1):
        c_pc = (pc + iv) % 12
        name = _spell(c_pc, use_flats) + q
        out.append({"degree": deg, "chord": name, "root_pc": c_pc, "quality": q or "maj"})
    return out


def inspect_key(key: str) -> dict[str, Any]:
    """Return full key signature, neighbor keys, scale notes, and diatonic triads."""
    pc, mode, idx = _parse_key(key)
    sig = SIGNATURE_COUNTS[idx]
    use_flats = sig < 0 or (sig == 0 and mode == "minor")
    accidentals = (
        list(SHARP_ORDER[:sig]) if sig > 0 else (list(FLAT_ORDER[: abs(sig)]) if sig < 0 else [])
    )
    scale_ivs = MAJOR_SCALE if mode == "major" else MINOR_SCALE
    scale_notes = [_spell((pc + iv) % 12, sig < 0) for iv in scale_ivs]
    parallel_mode = "minor" if mode == "major" else "major"
    parallel_idx = MAJOR_PC_TO_INDEX[(pc + 3) % 12 if parallel_mode == "minor" else pc]
    return {
        "key": _key_label(idx, mode),
        "mode": mode,
        "circle_index": idx,
        "signature_count": abs(sig),
        "signature_type": "sharps" if sig > 0 else ("flats" if sig < 0 else "none"),
        "accidentals": accidentals,
        "relative_key": _key_label(idx, parallel_mode),
        "parallel_key": _key_label(parallel_idx, parallel_mode),
        "neighbors": {
            "counterclockwise_subdominant": _key_label(idx - 1, mode),
            "clockwise_dominant": _key_label(idx + 1, mode),
        },
        "scale_notes": scale_notes,
        "diatonic_triads": [d["chord"] for d in _diatonic_triads(pc, mode, sig < 0)],
    }


def _shared_and_distance(from_key: str, to_key: str) -> dict[str, Any]:
    pc1, m1, idx1 = _parse_key(from_key)
    pc2, m2, idx2 = _parse_key(to_key)
    raw_diff = (idx2 - idx1) % 12
    cw_steps = raw_diff
    ccw_steps = (idx1 - idx2) % 12
    dist = min(cw_steps, ccw_steps)
    direction = "none" if dist == 0 else ("clockwise" if cw_steps <= ccw_steps else "counterclockwise")

    s1 = {(pc1 + iv) % 12 for iv in (MAJOR_SCALE if m1 == "major" else MINOR_SCALE)}
    s2 = {(pc2 + iv) % 12 for iv in (MAJOR_SCALE if m2 == "major" else MINOR_SCALE)}
    shared_pcs = sorted(s1 & s2)
    use_flats = SIGNATURE_COUNTS[idx2] < 0

    t1 = _diatonic_triads(pc1, m1, SIGNATURE_COUNTS[idx1] < 0)
    t2 = _diatonic_triads(pc2, m2, use_flats)
    map2 = {(t["root_pc"], t["quality"]): t for t in t2}
    pivots = []
    for ch in t1:
        k = (ch["root_pc"], ch["quality"])
        if k in map2:
            pivots.append({
                "chord": ch["chord"],
                "from_degree": ch["degree"],
                "to_degree": map2[k]["degree"],
            })

    if idx1 == idx2 and m1 == m2:
        rel = "identical"
    elif idx1 == idx2 and m1 != m2:
        rel = "relative"
    elif pc1 == pc2 and m1 != m2:
        rel = "parallel"
    elif dist == 1:
        rel = "closely_related"
    elif dist <= 2:
        rel = "near_related"
    elif dist == 6:
        rel = "tritone_distant"
    else:
        rel = "distant"

    return {
        "from_key": _key_label(idx1, m1),
        "to_key": _key_label(idx2, m2),
        "circle_distance": dist,
        "shortest_direction": direction,
        "relationship": rel,
        "shared_note_count": len(shared_pcs),
        "shared_notes": [_spell(pc, use_flats) for pc in shared_pcs],
        "pivot_chords": pivots,
        "_meta": (pc1, m1, idx1, pc2, m2, idx2, cw_steps, ccw_steps),
    }


def compute_key_distance(from_key: str, to_key: str) -> dict[str, Any]:
    """Compute Circle-of-Fifths step distance, shared notes, and common pivot chords."""
    res = _shared_and_distance(from_key, to_key)
    res.pop("_meta", None)
    return res


def find_modulation_path(from_key: str, to_key: str) -> dict[str, Any]:
    """Suggest pivot-chord, dominant-cadence, and stepped Circle-of-Fifths modulation plans."""
    info = _shared_and_distance(from_key, to_key)
    pc1, m1, idx1, pc2, m2, idx2, cw, ccw = info.pop("_meta")
    use_flats_tgt = SIGNATURE_COUNTS[idx2] < 0
    src_tonic = _spell(pc1, SIGNATURE_COUNTS[idx1] < 0) + ("m" if m1 == "minor" else "")
    tgt_tonic = _spell(pc2, use_flats_tgt) + ("m" if m2 == "minor" else "")
    tgt_dom = _spell((pc2 + 7) % 12, use_flats_tgt) + "7"
    tgt_ii = _spell((pc2 + 2) % 12, use_flats_tgt) + ("m7b5" if m2 == "minor" else "m7")

    strategies: list[dict[str, Any]] = []
    if info["pivot_chords"]:
        best_pivot = info["pivot_chords"][0]["chord"]
        strategies.append({
            "strategy": "common_pivot_chord",
            "smoothness": "high",
            "progression": [src_tonic, best_pivot, tgt_ii, tgt_dom, tgt_tonic],
            "note": f"'{best_pivot}' belongs diatonically to both {info['from_key']} and {info['to_key']}.",
        })
    strategies.append({
        "strategy": "secondary_dominant_prep",
        "smoothness": "medium",
        "progression": [src_tonic, tgt_dom, tgt_tonic],
        "note": f"Direct V7-I tonicization using {tgt_dom} to establish {tgt_tonic}.",
    })
    step = 1 if cw <= ccw else -1
    dist = min(cw, ccw)
    wheel_steps = [_key_label(idx1 + step * k, m1 if k < dist else m2) for k in range(dist + 1)]
    return {
        "from_key": info["from_key"],
        "to_key": info["to_key"],
        "circle_distance": dist,
        "relationship": info["relationship"],
        "wheel_path": wheel_steps,
        "pivot_chord_count": len(info["pivot_chords"]),
        "strategies": strategies,
    }


def render_circle_svg(
    highlight_from: str | None = None,
    highlight_to: str | None = None,
    title: str = "Circle of Fifths",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG Circle-of-Fifths wheel."""
    from_idx = _parse_key(highlight_from)[2] if highlight_from else None
    to_idx = _parse_key(highlight_to)[2] if highlight_to else None
    cx, cy = 220, 232
    r_outer, r_mid, r_inner = 172, 118, 66
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 460" width="440" height="460">',
        '<rect width="440" height="460" fill="#0f172a" rx="14"/>',
        f'<text x="220" y="28" text-anchor="middle" fill="#f8fafc" font-family="sans-serif" font-size="16" font-weight="bold">{html.escape(title)}</text>',
        f'<circle cx="{cx}" cy="{cy}" r="{r_outer}" fill="#1e293b" stroke="#475569" stroke-width="2"/>',
        f'<circle cx="{cx}" cy="{cy}" r="{r_mid}" fill="#0f172a" stroke="#475569" stroke-width="2"/>',
        f'<circle cx="{cx}" cy="{cy}" r="{r_inner}" fill="#1e293b" stroke="#334155" stroke-width="2"/>',
    ]

    for i in range(12):
        angle = math.radians(i * 30 - 90)
        sx = cx + r_outer * math.cos(math.radians(i * 30 - 105))
        sy = cy + r_outer * math.sin(math.radians(i * 30 - 105))
        ix = cx + r_inner * math.cos(math.radians(i * 30 - 105))
        iy = cy + r_inner * math.sin(math.radians(i * 30 - 105))
        parts.append(f'<line x1="{ix:.1f}" y1="{iy:.1f}" x2="{sx:.1f}" y2="{sy:.1f}" stroke="#334155" stroke-width="1"/>')

        mx = cx + 145 * math.cos(angle)
        my = cy + 145 * math.sin(angle)
        mnx = cx + 92 * math.cos(angle)
        mny = cy + 92 * math.sin(angle)
        fill_maj = "#38bdf8" if i == from_idx else ("#22c55e" if i == to_idx else "#f8fafc")
        if i in {from_idx, to_idx}:
            ring_color = "#38bdf8" if i == from_idx else "#22c55e"
            parts.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="18" fill="{ring_color}" fill-opacity="0.25" stroke="{ring_color}" stroke-width="2"/>')
        parts.append(f'<text x="{mx:.1f}" y="{my + 5:.1f}" text-anchor="middle" fill="{fill_maj}" font-family="sans-serif" font-size="14" font-weight="bold">{CIRCLE_MAJOR[i]}</text>')
        parts.append(f'<text x="{mnx:.1f}" y="{mny + 4:.1f}" text-anchor="middle" fill="#cbd5e1" font-family="sans-serif" font-size="11">{CIRCLE_MINOR[i]}</text>')

    if from_idx is not None and to_idx is not None and from_idx != to_idx:
        a1 = math.radians(from_idx * 30 - 90)
        a2 = math.radians(to_idx * 30 - 90)
        x1, y1 = cx + 145 * math.cos(a1), cy + 145 * math.sin(a1)
        x2, y2 = cx + 145 * math.cos(a2), cy + 145 * math.sin(a2)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#facc15" stroke-width="2.5" stroke-dasharray="6,4"/>')

    parts.append("</svg>")
    return {
        "highlight_from": highlight_from,
        "highlight_to": highlight_to,
        "svg": "\n".join(parts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "inspect_key":
        return inspect_key(**args)
    if name == "compute_key_distance":
        return compute_key_distance(**args)
    if name == "find_modulation_path":
        return find_modulation_path(**args)
    if name == "render_circle_svg":
        return render_circle_svg(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Circle of Fifths, Modulation & Key Lab CLI")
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
