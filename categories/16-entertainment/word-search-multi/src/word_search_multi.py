"""Pure Python 3.12 stdlib 8-direction bilingual EN/CJK word-search generator, solver, and SVG exporter."""

from __future__ import annotations

import argparse
import html
import json
import random
from typing import Any

PLUGIN_ID = "superai-word-search-multi"

DIRECTIONS_MAP: dict[str, tuple[int, int]] = {
    "E": (0, 1),
    "S": (1, 0),
    "SE": (1, 1),
    "SW": (1, -1),
    "W": (0, -1),
    "N": (-1, 0),
    "NW": (-1, -1),
    "NE": (-1, 1),
}

DIRECTION_PRESETS: dict[str, tuple[str, ...]] = {
    "easy": ("E", "S"),
    "medium": ("E", "S", "SE", "NE"),
    "hard": ("E", "S", "SE", "SW", "W", "N", "NW", "NE"),
}

EN_FILLER = "ETAOINSHRDLCUMWFGYPBVKJXQZ"
CJK_FILLER = "天地玄黄宇宙洪荒日月盈昃辰宿列张山川湖海风花雪月松竹梅兰琴棋书画云霞雾露星光影声"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_word_search",
        "description": "Generate a seeded 2/4/8-direction English or CJK word-search grid with answer-key coordinates.",
        "inputSchema": {
            "type": "object",
            "required": ["words"],
            "properties": {
                "words": {"type": "array", "items": {"type": "string"}},
                "size": {"type": "integer", "minimum": 4, "maximum": 24, "default": 10},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"], "default": "hard"},
                "seed": {"type": "integer", "default": 42},
                "prefer_overlaps": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "solve_word_search",
        "description": "Find all target word occurrences and directions inside a character grid.",
        "inputSchema": {
            "type": "object",
            "required": ["rows", "words"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "words": {"type": "array", "items": {"type": "string"}},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"], "default": "hard"},
            },
        },
    },
    {
        "name": "verify_puzzle",
        "description": "Audit a word-search grid for duplicate matches, missing words, overlap ratio, and direction balance.",
        "inputSchema": {
            "type": "object",
            "required": ["rows", "words"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "words": {"type": "array", "items": {"type": "string"}},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"], "default": "hard"},
            },
        },
    },
    {
        "name": "render_puzzle",
        "description": "Render a word-search puzzle as standalone zero-CDN SVG and printable HTML with optional answer highlights.",
        "inputSchema": {
            "type": "object",
            "required": ["words"],
            "properties": {
                "words": {"type": "array", "items": {"type": "string"}},
                "size": {"type": "integer", "minimum": 4, "maximum": 24, "default": 10},
                "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"], "default": "hard"},
                "seed": {"type": "integer", "default": 42},
                "show_answers": {"type": "boolean", "default": False},
                "title": {"type": "string", "default": "Word-Search Puzzle"},
            },
        },
    },
]


def _is_cjk_char(ch: str) -> bool:
    code = ord(ch)
    return 0x4E00 <= code <= 0x9FFF


def _clean_word(word: str) -> str:
    return "".join(ch.upper() for ch in word.strip() if not ch.isspace())


def _choose_filler(words: list[str], rng: random.Random) -> str:
    cjk_cnt = sum(1 for w in words for ch in w if _is_cjk_char(ch))
    total_cnt = sum(len(w) for w in words)
    if total_cnt > 0 and cjk_cnt / total_cnt >= 0.5:
        pool = list(dict.fromkeys(CJK_FILLER + "".join(words)))
        return rng.choice(pool)
    return rng.choice(EN_FILLER)


def generate_word_search(
    words: list[str],
    size: int = 10,
    difficulty: str = "hard",
    seed: int = 42,
    prefer_overlaps: bool = True,
) -> dict[str, Any]:
    """Generate a reproducible bilingual 2/4/8-direction word-search puzzle."""
    if not isinstance(words, list) or not words:
        raise ValueError("words must be a non-empty list of strings.")
    if not (4 <= size <= 24):
        raise ValueError("size must be between 4 and 24.")
    if difficulty not in DIRECTION_PRESETS:
        raise ValueError("difficulty must be 'easy', 'medium', or 'hard'.")

    cleaned = [_clean_word(w) for w in words if _clean_word(w)]
    if not cleaned:
        raise ValueError("words must contain at least one non-empty word.")
    max_len = max(len(w) for w in cleaned)
    if max_len > size:
        raise ValueError(f"Word length {max_len} exceeds grid size {size}.")

    rng = random.Random(seed)
    dir_names = DIRECTION_PRESETS[difficulty]
    grid = [["" for _ in range(size)] for _ in range(size)]
    placements: list[dict[str, Any]] = []
    unplaced: list[str] = []
    used_cells: dict[tuple[int, int], int] = {}

    # Place longer words first to minimize collisions
    ordered = sorted(cleaned, key=lambda w: (-len(w), w))
    for word in ordered:
        candidates: list[tuple[int, int, int, str]] = []
        for d_name in dir_names:
            dr, dc = DIRECTIONS_MAP[d_name]
            for r in range(size):
                for c in range(size):
                    er = r + (len(word) - 1) * dr
                    ec = c + (len(word) - 1) * dc
                    if not (0 <= er < size and 0 <= ec < size):
                        continue
                    overlaps = 0
                    ok = True
                    for k, ch in enumerate(word):
                        cell = grid[r + k * dr][c + k * dc]
                        if cell == "":
                            continue
                        if cell == ch:
                            overlaps += 1
                        else:
                            ok = False
                            break
                    if ok:
                        candidates.append((overlaps, r, c, d_name))
        if not candidates:
            unplaced.append(word)
            continue
        if prefer_overlaps:
            best_ov = max(x[0] for x in candidates)
            top = [x for x in candidates if x[0] == best_ov] if best_ov > 0 else candidates
            ov, r0, c0, d_name = rng.choice(top)
        else:
            ov, r0, c0, d_name = rng.choice(candidates)
        dr, dc = DIRECTIONS_MAP[d_name]
        coords = []
        for k, ch in enumerate(word):
            rr, cc = r0 + k * dr, c0 + k * dc
            grid[rr][cc] = ch
            used_cells[(rr, cc)] = used_cells.get((rr, cc), 0) + 1
            coords.append([rr, cc])
        placements.append({
            "word": word,
            "start": [r0, c0],
            "end": coords[-1],
            "direction": d_name,
            "overlaps": ov,
            "coords": coords,
        })

    for r in range(size):
        for c in range(size):
            if grid[r][c] == "":
                grid[r][c] = _choose_filler(cleaned, rng)

    total_word_letters = sum(len(p["word"]) for p in placements)
    overlap_cells = sum(1 for v in used_cells.values() if v >= 2)
    rows = ["".join(r) for r in grid]
    return {
        "seed": seed,
        "size": size,
        "difficulty": difficulty,
        "placed_count": len(placements),
        "unplaced_words": unplaced,
        "overlap_cells": overlap_cells,
        "density": round(len(used_cells) / (size * size), 4),
        "overlap_ratio": round(overlap_cells / max(len(used_cells), 1), 4),
        "total_word_letters": total_word_letters,
        "rows": rows,
        "placements": sorted(placements, key=lambda p: p["word"]),
        "ascii": "\n".join(" ".join(r) for r in grid),
    }


def solve_word_search(
    rows: list[str],
    words: list[str],
    difficulty: str = "hard",
) -> dict[str, Any]:
    """Locate all occurrences of target words in a grid across allowed directions."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list of strings.")
    if difficulty not in DIRECTION_PRESETS:
        raise ValueError("difficulty must be 'easy', 'medium', or 'hard'.")
    h = len(rows)
    w = len(rows[0])
    if any(len(r) != w for r in rows):
        raise ValueError("All grid rows must have equal length.")
    grid = [list(r.upper()) for r in rows]
    dir_names = DIRECTION_PRESETS[difficulty]

    matches: dict[str, list[dict[str, Any]]] = {}
    missing: list[str] = []
    for raw in words:
        word = _clean_word(raw)
        if not word:
            continue
        hits: list[dict[str, Any]] = []
        for r in range(h):
            for c in range(w):
                if grid[r][c] != word[0]:
                    continue
                for d_name in dir_names:
                    dr, dc = DIRECTIONS_MAP[d_name]
                    er = r + (len(word) - 1) * dr
                    ec = c + (len(word) - 1) * dc
                    if not (0 <= er < h and 0 <= ec < w):
                        continue
                    if all(grid[r + k * dr][c + k * dc] == word[k] for k in range(len(word))):
                        hits.append({
                            "start": [r, c],
                            "end": [er, ec],
                            "direction": d_name,
                            "coords": [[r + k * dr, c + k * dc] for k in range(len(word))],
                        })
        matches[word] = hits
        if not hits:
            missing.append(word)

    return {
        "word_count": len(matches),
        "found_count": len(matches) - len(missing),
        "all_found": len(missing) == 0,
        "missing_words": missing,
        "matches": matches,
    }


def verify_puzzle(
    rows: list[str],
    words: list[str],
    difficulty: str = "hard",
) -> dict[str, Any]:
    """Audit a word-search puzzle for missing/duplicate hits and direction balance."""
    solved = solve_word_search(rows, words, difficulty=difficulty)
    duplicates = {w: len(h) for w, h in solved["matches"].items() if len(h) > 1}
    dir_counts: dict[str, int] = {}
    covered: set[tuple[int, int]] = set()
    overlap_set: set[tuple[int, int]] = set()
    for hits in solved["matches"].values():
        if not hits:
            continue
        primary = hits[0]
        dir_counts[primary["direction"]] = dir_counts.get(primary["direction"], 0) + 1
        for r, c in primary["coords"]:
            if (r, c) in covered:
                overlap_set.add((r, c))
            covered.add((r, c))
    total_cells = len(rows) * len(rows[0])
    return {
        "valid": solved["all_found"],
        "missing_words": solved["missing_words"],
        "duplicate_occurrences": duplicates,
        "direction_distribution": dict(sorted(dir_counts.items())),
        "covered_cells": len(covered),
        "overlap_cells": len(overlap_set),
        "coverage_ratio": round(len(covered) / total_cells, 4),
    }


def render_puzzle(
    words: list[str],
    size: int = 10,
    difficulty: str = "hard",
    seed: int = 42,
    show_answers: bool = False,
    title: str = "Word-Search Puzzle",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG and printable HTML word-search puzzle."""
    puzzle = generate_word_search(words, size=size, difficulty=difficulty, seed=seed)
    ans_cells = (
        {(r, c) for p in puzzle["placements"] for r, c in p["coords"]}
        if show_answers
        else set()
    )
    cell = 38
    pad = 20
    svg_w = size * cell + pad * 2
    svg_h = size * cell + pad * 2 + 30
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">',
        f'<rect width="{svg_w}" height="{svg_h}" fill="#ffffff" stroke="#cbd5e1" rx="8"/>',
        f'<text x="{svg_w // 2}" y="22" text-anchor="middle" fill="#0f172a" font-family="sans-serif" font-size="14" font-weight="bold">{html.escape(title)}</text>',
    ]
    for r in range(size):
        for c in range(size):
            x = pad + c * cell
            y = pad + 14 + r * cell
            fill = "#fef08a" if (r, c) in ans_cells else "#f8fafc"
            ch = puzzle["rows"][r][c]
            parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{fill}" stroke="#cbd5e1"/>')
            parts.append(
                f'<text x="{x + cell // 2}" y="{y + cell // 2 + 5}" text-anchor="middle" '
                f'fill="#0f172a" font-family="sans-serif" font-size="16" font-weight="bold">{html.escape(ch)}</text>'
            )
    parts.append("</svg>")
    svg = "\n".join(parts)

    word_badges = "".join(
        f"<span>{html.escape(p['word'])}</span>" for p in puzzle["placements"]
    )
    page_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:sans-serif;background:#f1f5f9;color:#0f172a;padding:24px;text-align:center;}"
        ".words{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:16px;}"
        ".words span{background:#e2e8f0;padding:4px 10px;border-radius:6px;font-weight:bold;}</style></head>"
        f"<body><h1>{html.escape(title)}</h1>{svg}<div class='words'>{word_badges}</div></body></html>"
    )
    return {
        "seed": seed,
        "size": size,
        "show_answers": show_answers,
        "placed_count": puzzle["placed_count"],
        "svg": svg,
        "html": page_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "generate_word_search":
        return generate_word_search(**args)
    if name == "solve_word_search":
        return solve_word_search(**args)
    if name == "verify_puzzle":
        return verify_puzzle(**args)
    if name == "render_puzzle":
        return render_puzzle(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bilingual & Diagonal Word-Search Forge CLI")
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
