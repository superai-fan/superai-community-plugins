"""Pure-Python quote cryptogram generator (derangement), pattern analyzer, progressive solver, and HTML exporter."""

from __future__ import annotations

import argparse
import html
import json
import random
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-cipher-cross-clue"

ALPHABET = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_cryptogram",
        "description": "Generate a deterministic monoalphabetic quote cryptogram with zero fixed-point letters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quote": {"type": "string", "description": "Plaintext quote to encrypt."},
                "author": {"type": "string", "description": "Optional quote attribution."},
                "seed": {"type": "integer", "description": "Deterministic random seed (default 42)."},
                "reveal_count": {"type": "integer", "description": "Number of starter letter hints to reveal (default 2)."},
            },
            "required": ["quote"],
        },
    },
    {
        "name": "analyze_word_patterns",
        "description": "Analyze cryptogram ciphertext for letter counts, single-letter words, and canonical word patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ciphertext": {"type": "string", "description": "Cryptogram ciphertext."},
            },
            "required": ["ciphertext"],
        },
    },
    {
        "name": "apply_cryptogram_guesses",
        "description": "Apply partial cipher->plain letter guesses, detect collisions, and report solved progress.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ciphertext": {"type": "string"},
                "guesses": {"type": "object", "description": "Map of CIPHER_LETTER -> plain_letter."},
                "expected_plaintext": {"type": "string", "description": "Optional target plaintext to verify correctness."},
            },
            "required": ["ciphertext", "guesses"],
        },
    },
    {
        "name": "export_cryptogram_html",
        "description": "Export a printable zero-CDN HTML cryptogram worksheet with letter-frequency box.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "puzzle": {"type": "object", "description": "Output dict from generate_cryptogram."},
                "title": {"type": "string", "description": "Worksheet title."},
                "show_solution": {"type": "boolean", "description": "Include revealed solution line."},
            },
            "required": ["puzzle"],
        },
    },
]


def _build_derangement(seed: int) -> dict[str, str]:
    rng = random.Random(seed)
    shuffled = ALPHABET[:]
    for _ in range(200):
        rng.shuffle(shuffled)
        if all(a != b for a, b in zip(ALPHABET, shuffled)):
            return dict(zip(ALPHABET, shuffled))
    # Guaranteed fallback derangement via shift.
    shift = rng.randint(1, 25)
    return {ALPHABET[i]: ALPHABET[(i + shift) % 26] for i in range(26)}


def _word_pattern(word: str) -> str:
    mapping: dict[str, str] = {}
    out: list[str] = []
    next_id = 1
    for ch in word.upper():
        if not ch.isalpha():
            continue
        if ch not in mapping:
            mapping[ch] = str(next_id)
            next_id += 1
        out.append(mapping[ch])
    return "-".join(out) if len(out) > 6 else "".join(out)


def generate_cryptogram(
    quote: str,
    author: str = "",
    seed: int = 42,
    reveal_count: int = 2,
) -> dict[str, Any]:
    """Generate a deterministic cryptogram where no letter maps to itself."""
    if not quote.strip() or not any(ch.isalpha() for ch in quote):
        raise ValueError("quote must contain at least one alphabetic letter.")
    if reveal_count < 0 or reveal_count > 10:
        raise ValueError("reveal_count must be between 0 and 10.")

    enc_map = _build_derangement(seed)
    upper_quote = quote.upper()
    cipher_chars = [enc_map.get(ch, ch) for ch in upper_quote]
    ciphertext = "".join(cipher_chars)
    upper_author = author.strip().upper()
    cipher_author = "".join(enc_map.get(ch, ch) for ch in upper_author) if upper_author else ""

    used_plain = sorted({ch for ch in upper_quote if ch.isalpha()})
    rng = random.Random(seed + 101)
    reveal_plain = rng.sample(used_plain, k=min(reveal_count, len(used_plain)))
    starter_hints = {enc_map[p]: p for p in sorted(reveal_plain)}
    fixed_points = [ch for ch in used_plain if enc_map[ch] == ch]
    counts = Counter(ch for ch in ciphertext if ch.isalpha())

    return {
        "seed": seed,
        "ciphertext": ciphertext,
        "cipher_author": cipher_author,
        "unique_letters": len(used_plain),
        "fixed_point_count": len(fixed_points),
        "starter_hints": starter_hints,
        "letter_counts": dict(sorted(counts.items())),
        "solution_quote": upper_quote,
        "solution_author": upper_author,
        "decode_key": {v: k for k, v in enc_map.items() if k in used_plain},
    }


def analyze_word_patterns(ciphertext: str) -> dict[str, Any]:
    """Compute cipher frequency rankings, canonical word patterns, and structural clues."""
    if not ciphertext.strip():
        raise ValueError("ciphertext cannot be empty.")
    words = re.findall(r"[A-Za-z']+", ciphertext.upper())
    counts = Counter(ch for ch in ciphertext.upper() if ch.isalpha())
    single_letter = sorted({w for w in words if len(w) == 1 and w.isalpha()})
    apostrophe_words = sorted({w for w in words if "'" in w})
    repeated_words = sorted({w for w in words if any(w[i] == w[i + 1] for i in range(len(w) - 1))})
    pattern_rows = []
    seen_w: set[str] = set()
    for w in words:
        alpha_w = "".join(ch for ch in w if ch.isalpha())
        if not alpha_w or alpha_w in seen_w:
            continue
        seen_w.add(alpha_w)
        pattern_rows.append({"word": alpha_w, "length": len(alpha_w), "pattern": _word_pattern(alpha_w)})
    return {
        "word_count": len(words),
        "unique_cipher_letters": len(counts),
        "top_frequencies": [{"letter": ch, "count": cnt} for ch, cnt in counts.most_common(10)],
        "single_letter_candidates": single_letter,
        "apostrophe_words": apostrophe_words,
        "double_letter_words": repeated_words,
        "word_patterns": pattern_rows,
    }


def apply_cryptogram_guesses(
    ciphertext: str,
    guesses: dict[str, str],
    expected_plaintext: str | None = None,
) -> dict[str, Any]:
    """Apply partial user substitutions, flag duplicate targets, and compute completion."""
    clean_map: dict[str, str] = {}
    used_targets: dict[str, list[str]] = {}
    for k, v in guesses.items():
        ck = str(k).strip().upper()
        cv = str(v).strip().upper()
        if len(ck) == 1 and ck.isalpha() and len(cv) == 1 and cv.isalpha():
            clean_map[ck] = cv
            used_targets.setdefault(cv, []).append(ck)

    collisions = [
        {"plain_letter": plain, "cipher_letters": sorted(ciphers)}
        for plain, ciphers in sorted(used_targets.items())
        if len(ciphers) > 1
    ]
    decoded_chars: list[str] = []
    cipher_total = 0
    cipher_filled = 0
    for ch in ciphertext.upper():
        if ch.isalpha():
            cipher_total += 1
            if ch in clean_map:
                decoded_chars.append(clean_map[ch])
                cipher_filled += 1
            else:
                decoded_chars.append("_")
        else:
            decoded_chars.append(ch)
    decoded = "".join(decoded_chars)
    completion = round((cipher_filled / max(1, cipher_total)) * 100.0, 1)
    is_solved: bool | None = None
    if expected_plaintext is not None:
        is_solved = decoded == expected_plaintext.upper()
    return {
        "decoded_preview": decoded,
        "letters_filled": cipher_filled,
        "letters_total": cipher_total,
        "completion_pct": completion,
        "has_collisions": bool(collisions),
        "collisions": collisions,
        "is_solved": is_solved,
    }


def export_cryptogram_html(
    puzzle: dict[str, Any],
    title: str = "Daily Cryptogram",
    show_solution: bool = False,
) -> dict[str, Any]:
    """Export a printable zero-CDN HTML cryptogram worksheet."""
    ct = str(puzzle.get("ciphertext", ""))
    if not ct:
        raise ValueError("puzzle.ciphertext cannot be empty.")
    hints: dict[str, str] = dict(puzzle.get("starter_hints", {}) or {})
    counts: dict[str, int] = dict(puzzle.get("letter_counts", {}) or {})
    slot_html: list[str] = []
    for word in ct.split(" "):
        cells: list[str] = []
        for ch in word:
            if ch.isalpha():
                hint_char = html.escape(hints.get(ch, ""))
                cells.append(f"<span class='cell'><span class='ans'>{hint_char or '&nbsp;'}</span><span class='cip'>{html.escape(ch)}</span></span>")
            else:
                cells.append(f"<span class='punct'>{html.escape(ch)}</span>")
        slot_html.append(f"<span class='word'>{''.join(cells)}</span>")

    freq_rows = "".join(
        f"<span><b>{html.escape(ch)}</b>:{cnt}</span>" for ch, cnt in sorted(counts.items())
    )
    sol_block = (
        f"<details open><summary>Solution</summary><p>{html.escape(str(puzzle.get('solution_quote', '')))}</p></details>"
        if show_solution
        else ""
    )
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 28px; color: #0f172a; }}
  .puzzle {{ display: flex; flex-wrap: wrap; gap: 14px; margin: 20px 0; }}
  .word {{ display: inline-flex; gap: 4px; }}
  .cell {{ display: inline-flex; flex-direction: column; align-items: center; width: 22px; }}
  .ans {{ width: 100%; border-bottom: 2px solid #334155; text-align: center; font-weight: 700; min-height: 20px; }}
  .cip {{ font-size: 12px; color: #475569; margin-top: 2px; }}
  .punct {{ align-self: flex-start; font-weight: 700; padding: 0 2px; }}
  .freq {{ display: flex; flex-wrap: wrap; gap: 10px; font-family: monospace; background: #f1f5f9; padding: 10px; border-radius: 6px; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
<div class="puzzle">{''.join(slot_html)}</div>
<div class="freq">{freq_rows}</div>
{sol_block}
</body>
</html>"""
    return {"title": title, "zero_cdn": True, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding cryptogram lab function."""
    args = arguments or {}
    if name == "generate_cryptogram":
        return generate_cryptogram(
            quote=str(args["quote"]),
            author=str(args.get("author", "")),
            seed=int(args.get("seed", 42)),
            reveal_count=int(args.get("reveal_count", 2)),
        )
    if name == "analyze_word_patterns":
        return analyze_word_patterns(ciphertext=str(args["ciphertext"]))
    if name == "apply_cryptogram_guesses":
        return apply_cryptogram_guesses(
            ciphertext=str(args["ciphertext"]),
            guesses=dict(args["guesses"]),
            expected_plaintext=args.get("expected_plaintext"),
        )
    if name == "export_cryptogram_html":
        return export_cryptogram_html(
            puzzle=dict(args["puzzle"]),
            title=str(args.get("title", "Daily Cryptogram")),
            show_solution=bool(args.get("show_solution", False)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cryptogram & Quote Puzzle Generator Lab CLI")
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
