"""Pure Python 3.12 stdlib Boggle/Countdown 4x4 letter-grid generator, DFS solver, and scorer."""

from __future__ import annotations

import argparse
import html
import json
import random
from typing import Any

PLUGIN_ID = "superai-word-anagram-game"

CLASSIC_DICE: tuple[str, ...] = (
    "AAEEGN", "ABBJOO", "ACHOPS", "AFFKPS",
    "AOOTTW", "CIMOTU", "DEILRX", "DELRVY",
    "DISTTY", "EEGHNW", "EEINSU", "EHRTVW",
    "EIOSST", "ELRTTY", "HIMNQU", "HLNNRZ",
)

LETTER_RARITY: dict[str, int] = {
    "A": 1, "E": 1, "I": 1, "O": 1, "U": 1, "L": 1, "N": 1, "S": 1, "T": 1, "R": 1,
    "D": 2, "G": 2,
    "B": 3, "C": 3, "M": 3, "P": 3,
    "F": 4, "H": 4, "V": 4, "W": 4, "Y": 4,
    "K": 5,
    "J": 8, "X": 8,
    "Q": 10, "Z": 10,
}

BUILTIN_DICT: tuple[str, ...] = (
    "ACT", "ART", "BAR", "BAT", "BED", "BIG", "BIT", "BOX", "CAR", "CAT", "CATS",
    "COD", "CODE", "CORE", "CORN", "CUP", "CUT", "DAY", "DEAL", "DIAL", "DISH",
    "DOG", "DOOR", "EAR", "EAST", "EAT", "END", "ERA", "FACE", "FAR", "FAST",
    "FIN", "FIND", "FINE", "FIRE", "FISH", "FIVE", "FLAG", "FLAT", "FLOW", "FOR",
    "GAME", "GATE", "GEAR", "GOLD", "GOOD", "GRID", "HAND", "HARD", "HAT", "HEAD",
    "HEAR", "HEAT", "HELP", "HERE", "HIDE", "HIGH", "HILL", "HINT", "HOLD", "HOME",
    "HOPE", "HORN", "HOUR", "IDEA", "IRON", "ITEM", "JOIN", "JUMP", "KEEP", "KEY",
    "KIND", "KING", "KITE", "LACE", "LAKE", "LAMP", "LAND", "LANE", "LAST", "LATE",
    "LEAD", "LEAF", "LEAN", "LEND", "LENS", "LESS", "LIFE", "LIFT", "LIKE", "LINE",
    "LION", "LIST", "LIVE", "LOAD", "LOCK", "LONG", "LOOK", "LOOP", "LORD", "LORE",
    "LOSE", "LOSS", "LOST", "LOUD", "LOVE", "LUCK", "MADE", "MAIN", "MAKE", "MAP",
    "MARK", "MASK", "MATE", "MEAL", "MEAN", "MEAT", "MEET", "MILD", "MILE", "MIND",
    "MINE", "MINT", "MIST", "MODE", "MOON", "MORE", "MOST", "MOVE", "NAME", "NEAR",
    "NEAT", "NECK", "NEED", "NEST", "NET", "NEWS", "NEXT", "NICE", "NINE", "NODE",
    "NONE", "NOON", "NORM", "NOSE", "NOTE", "OPEN", "OREN", "PACE", "PACK", "PAGE",
    "PAID", "PAIN", "PAIR", "PALE", "PALM", "PARK", "PART", "PASS", "PAST", "PATH",
    "PEAK", "PEAR", "PEN", "PET", "PICK", "PILE", "PINE", "PINK", "PLAN", "PLAY",
    "PLOT", "POEM", "POET", "POLL", "POND", "POOL", "PORT", "POST", "PURE", "PUSH",
    "QUIZ", "RACE", "RAIN", "RANK", "RARE", "RATE", "READ", "REAL", "RED", "REST",
    "RICE", "RICH", "RIDE", "RING", "RISE", "RISK", "ROAD", "ROAR", "ROCK", "ROLE",
    "ROLL", "ROOF", "ROOM", "ROOT", "ROPE", "ROSE", "RULE", "RUN", "SAFE", "SAIL",
    "SALE", "SALT", "SAME", "SAND", "SAVE", "SCAN", "SEAL", "SEAT", "SEED", "SEEK",
    "SEEN", "SELF", "SELL", "SEND", "SENT", "SHIP", "SHOP", "SHOT", "SHOW", "SIDE",
    "SIGN", "SILK", "SING", "SINK", "SITE", "SIZE", "SKIN", "SLOW", "SNOW", "SOFT",
    "SOIL", "SOLD", "SOLE", "SOME", "SONG", "SOON", "SORT", "SOUL", "SPAN", "SPIN",
    "SPOT", "STAR", "STAY", "STEP", "STOP", "SUN", "SURE", "SWIM", "TAIL", "TAKE",
    "TALE", "TALK", "TALL", "TANK", "TAPE", "TASK", "TEAM", "TEAR", "TELL", "TEND",
    "TENT", "TERM", "TEST", "TEXT", "THAN", "THAT", "THEM", "THEN", "THIN", "THIS",
    "TIDE", "TILE", "TIME", "TINY", "TIRE", "TONE", "TOOL", "TOUR", "TOWN", "TREE",
    "TRIM", "TRIP", "TRUE", "TUBE", "TUNE", "TURN", "TWIN", "TYPE", "UNIT", "UPON",
    "USED", "USER", "VALE", "VAST", "VERB", "VIEW", "VINE", "VOID", "VOTE", "WAIT",
    "WAKE", "WALK", "WALL", "WANT", "WARM", "WARN", "WASH", "WAVE", "WEAK", "WEAR",
    "WEEK", "WELL", "WEST", "WHAT", "WHEN", "WIDE", "WILD", "WILL", "WIND", "WINE",
    "WING", "WIRE", "WISE", "WISH", "WITH", "WOOD", "WORD", "WORK", "YARD", "YEAR",
    "ZERO", "ZONE", "SCALE", "SCORE", "SHAPE", "SHARE", "SHARP", "SHEET", "SHELL",
    "SHIFT", "SHINE", "SHIRT", "SHORT", "SIGHT", "SKILL", "SLEEP", "SLIDE", "SMALL",
    "SMILE", "SMOKE", "SOLID", "SOLVE", "SOUND", "SPACE", "SPARE", "SPARK", "SPEAK",
    "SPEED", "SPELL", "SPEND", "SPORT", "STAGE", "STAIR", "STAMP", "STAND", "STARE",
    "START", "STATE", "STEAM", "STEEL", "STICK", "STONE", "STORE", "STORM", "STORY",
    "STRIP", "STUDY", "STYLE", "SUGAR", "SWEET", "TABLE", "TASTE", "TEACH", "THANK",
    "THEME", "THICK", "THING", "THINK", "THREE", "THROW", "TIGER", "TIMER", "TITLE",
    "TODAY", "TOKEN", "TOPIC", "TOTAL", "TOUCH", "TOWER", "TRACE", "TRACK", "TRADE",
    "TRAIL", "TRAIN", "TREAT", "TREND", "TRIAL", "TRICK", "TRUCK", "TRUST", "TRUTH",
    "UNION", "UPPER", "URBAN", "USAGE", "VALID", "VALUE", "VIDEO", "VISIT", "VOICE",
    "WATCH", "WATER", "WHEEL", "WHERE", "WHICH", "WHILE", "WHITE", "WHOLE", "WORLD",
    "WORTH", "WRITE", "YIELD", "YOUNG", "YOUTH",
)

NEIGHBORS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_board",
        "description": "Generate a deterministic 4x4 Boggle-style letter grid using classic 16-dice frequencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "solve_grid",
        "description": "Find all valid dictionary words traceable through adjacent tiles using prefix-pruned DFS.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "dictionary": {"type": "array", "items": {"type": "string"}},
                "min_length": {"type": "integer", "minimum": 2, "maximum": 12, "default": 3},
                "scoring": {"type": "string", "enum": ["boggle", "rarity"], "default": "boggle"},
            },
        },
    },
    {
        "name": "score_words",
        "description": "Score a list of words under boggle or rarity rules, optionally verifying grid paths.",
        "inputSchema": {
            "type": "object",
            "required": ["words"],
            "properties": {
                "words": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "items": {"type": "string"}},
                "scoring": {"type": "string", "enum": ["boggle", "rarity"], "default": "boggle"},
            },
        },
    },
    {
        "name": "render_board_html",
        "description": "Render a standalone zero-CDN HTML and inline SVG letter board with optional path highlight.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "highlight_word": {"type": "string"},
                "title": {"type": "string", "default": "Word Grid Challenge"},
            },
        },
    },
]


def _word_points(word: str, scoring: str = "boggle") -> int:
    w = word.upper()
    if scoring == "rarity":
        raw = sum(LETTER_RARITY.get(ch, 1) for ch in w)
        return raw + (5 if len(w) >= 6 else 0)
    length = len(w)
    if length < 3:
        return 0
    if length <= 4:
        return 1
    if length == 5:
        return 2
    if length == 6:
        return 3
    if length == 7:
        return 5
    return 11


def _parse_grid(rows: list[str]) -> list[list[str]]:
    if not isinstance(rows, list) or not (3 <= len(rows) <= 6):
        raise ValueError("rows must be a list of 3..6 equal-length strings.")
    n = len(rows)
    grid: list[list[str]] = []
    for i, rstr in enumerate(rows):
        up = rstr.strip().upper()
        if len(up) != n or not up.isalpha():
            raise ValueError(f"Row {i} must contain exactly {n} alphabetic characters.")
        grid.append(list(up))
    return grid


def generate_board(seed: int = 42) -> dict[str, Any]:
    """Generate a reproducible 4x4 Boggle board from classic 16-dice definitions."""
    rng = random.Random(seed)
    dice = list(CLASSIC_DICE)
    rng.shuffle(dice)
    letters = [rng.choice(die) for die in dice]
    rows = ["".join(letters[i * 4 : (i + 1) * 4]) for i in range(4)]
    vowels = sum(1 for ch in letters if ch in "AEIOU")
    return {
        "seed": seed,
        "size": 4,
        "rows": rows,
        "vowel_count": vowels,
        "vowel_ratio": round(vowels / 16.0, 4),
        "ascii": "\n".join(" ".join(r) for r in rows),
    }


def _build_prefix_set(words: set[str]) -> set[str]:
    prefixes: set[str] = set()
    for w in words:
        for i in range(1, len(w) + 1):
            prefixes.add(w[:i])
    return prefixes


def _find_paths_in_grid(
    grid: list[list[str]],
    word_set: set[str],
    min_length: int,
) -> dict[str, list[list[int]]]:
    n = len(grid)
    prefixes = _build_prefix_set(word_set)
    found: dict[str, list[list[int]]] = {}

    def dfs(r: int, c: int, prefix: str, path: list[list[int]], visited: set[tuple[int, int]]) -> None:
        if prefix not in prefixes:
            return
        if len(prefix) >= min_length and prefix in word_set and prefix not in found:
            found[prefix] = [p[:] for p in path]
        for dr, dc in NEIGHBORS:
            rr, cc = r + dr, c + dc
            if 0 <= rr < n and 0 <= cc < n and (rr, cc) not in visited:
                visited.add((rr, cc))
                path.append([rr, cc])
                dfs(rr, cc, prefix + grid[rr][cc], path, visited)
                path.pop()
                visited.remove((rr, cc))

    for r in range(n):
        for c in range(n):
            dfs(r, c, grid[r][c], [[r, c]], {(r, c)})
    return found


def solve_grid(
    rows: list[str],
    dictionary: list[str] | None = None,
    min_length: int = 3,
    scoring: str = "boggle",
) -> dict[str, Any]:
    """Discover all valid dictionary words on the letter grid via prefix-pruned DFS."""
    if not (2 <= min_length <= 12):
        raise ValueError("min_length must be between 2 and 12.")
    if scoring not in {"boggle", "rarity"}:
        raise ValueError("scoring must be 'boggle' or 'rarity'.")
    grid = _parse_grid(rows)
    pool = dictionary if dictionary is not None else list(BUILTIN_DICT)
    word_set = {w.strip().upper() for w in pool if w.strip().isalpha() and len(w.strip()) >= min_length}
    found = _find_paths_in_grid(grid, word_set, min_length)
    items = [
        {"word": w, "length": len(w), "points": _word_points(w, scoring), "path": path}
        for w, path in found.items()
    ]
    items.sort(key=lambda x: (-x["points"], -x["length"], x["word"]))
    total_pts = sum(x["points"] for x in items)
    return {
        "size": len(grid),
        "scoring": scoring,
        "min_length": min_length,
        "found_count": len(items),
        "total_points": total_pts,
        "best_word": items[0]["word"] if items else None,
        "words": items,
    }


def score_words(
    words: list[str],
    rows: list[str] | None = None,
    scoring: str = "boggle",
) -> dict[str, Any]:
    """Score submitted words with optional verification against a letter grid."""
    if not isinstance(words, list) or not words:
        raise ValueError("words must be a non-empty list.")
    if scoring not in {"boggle", "rarity"}:
        raise ValueError("scoring must be 'boggle' or 'rarity'.")
    grid = _parse_grid(rows) if rows is not None else None
    unique_norm = list(dict.fromkeys(w.strip().upper() for w in words if w.strip()))
    valid_paths = _find_paths_in_grid(grid, set(unique_norm), 1) if grid is not None else None

    entries = []
    total = 0
    invalid = []
    for w in unique_norm:
        on_board = True if valid_paths is None else (w in valid_paths)
        pts = _word_points(w, scoring) if (on_board and w.isalpha()) else 0
        total += pts
        if not on_board:
            invalid.append(w)
        entries.append({
            "word": w,
            "on_board": on_board,
            "points": pts,
            "path": valid_paths.get(w) if valid_paths is not None else None,
        })
    return {
        "scoring": scoring,
        "submitted_count": len(words),
        "unique_count": len(unique_norm),
        "total_points": total,
        "invalid_words": invalid,
        "entries": entries,
    }


def render_board_html(
    rows: list[str],
    highlight_word: str | None = None,
    title: str = "Word Grid Challenge",
) -> dict[str, Any]:
    """Render a zero-CDN HTML page with inline SVG board and optional highlighted path."""
    grid = _parse_grid(rows)
    n = len(grid)
    hl_path: list[list[int]] = []
    if highlight_word:
        w = highlight_word.strip().upper()
        found = _find_paths_in_grid(grid, {w}, 1)
        hl_path = found.get(w, [])
    hl_set = {(p[0], p[1]) for p in hl_path}

    cell = 64
    pad = 16
    dim = n * cell + pad * 2
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" width="{dim}" height="{dim}">',
        f'<rect width="{dim}" height="{dim}" fill="#1e293b" rx="14"/>',
    ]
    if len(hl_path) >= 2:
        pts = " ".join(f"{pad + p[1] * cell + cell // 2},{pad + p[0] * cell + cell // 2}" for p in hl_path)
        parts.append(f'<polyline points="{pts}" fill="none" stroke="#38bdf8" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" opacity="0.65"/>')
    for r in range(n):
        for c in range(n):
            x = pad + c * cell + 5
            y = pad + r * cell + 5
            fill = "#fef08a" if (r, c) in hl_set else "#f8fafc"
            stroke = "#0284c7" if (r, c) in hl_set else "#cbd5e1"
            parts.append(f'<rect x="{x}" y="{y}" width="{cell - 10}" height="{cell - 10}" fill="{fill}" stroke="{stroke}" stroke-width="2" rx="10"/>')
            parts.append(
                f'<text x="{x + (cell - 10) // 2}" y="{y + (cell - 10) // 2 + 8}" text-anchor="middle" '
                f'fill="#0f172a" font-family="sans-serif" font-size="24" font-weight="bold">{html.escape(grid[r][c])}</text>'
            )
    parts.append("</svg>")
    svg = "\n".join(parts)

    page = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:sans-serif;background:#0f172a;color:#f8fafc;text-align:center;padding:24px;}"
        "h1{font-size:20px;margin-bottom:16px;}</style></head>"
        f"<body><h1>{html.escape(title)}</h1>{svg}</body></html>"
    )
    return {
        "highlight_word": highlight_word,
        "highlight_found": bool(hl_path) if highlight_word else None,
        "highlight_path": hl_path,
        "svg": svg,
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "generate_board":
        return generate_board(**args)
    if name == "solve_grid":
        return solve_grid(**args)
    if name == "score_words":
        return score_words(**args)
    if name == "render_board_html":
        return render_board_html(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Countdown / Boggle Grid Word Finder Lab CLI")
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
