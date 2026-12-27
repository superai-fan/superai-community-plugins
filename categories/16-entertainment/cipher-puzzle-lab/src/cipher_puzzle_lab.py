"""Pure-Python classical cipher studio (Caesar, Vigenere, Atbash, Rail Fence, Playfair) for puzzles and education."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-cipher-puzzle-lab"

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
EN_FREQ: dict[str, float] = {
    "A": 0.08167, "B": 0.01492, "C": 0.02782, "D": 0.04253, "E": 0.12702,
    "F": 0.02228, "G": 0.02015, "H": 0.06094, "I": 0.06966, "J": 0.00153,
    "K": 0.00772, "L": 0.04025, "M": 0.02406, "N": 0.06749, "O": 0.07507,
    "P": 0.01929, "Q": 0.00095, "R": 0.05987, "S": 0.06327, "T": 0.09056,
    "U": 0.02758, "V": 0.00978, "W": 0.02360, "X": 0.00150, "Y": 0.01974,
    "Z": 0.00074,
}
SUPPORTED_CIPHERS = ("caesar", "vigenere", "atbash", "rail_fence", "playfair")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "transform_cipher",
        "description": "Encode or decode text using Caesar, Vigenere, Atbash, Rail Fence, or Playfair classical ciphers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cipher": {"type": "string", "enum": list(SUPPORTED_CIPHERS)},
                "mode": {"type": "string", "enum": ["encode", "decode"], "description": "Default encode."},
                "text": {"type": "string", "description": "Input plaintext or ciphertext."},
                "key": {"description": "Shift int for Caesar, word for Vigenere/Playfair, rail count int for Rail Fence."},
            },
            "required": ["cipher", "text"],
        },
    },
    {
        "name": "analyze_frequency",
        "description": "Compute letter frequencies, ASCII bar chart, Index of Coincidence, and top bigrams.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to analyze."},
                "top_n": {"type": "integer", "description": "Number of top bigrams to include (default 8)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "crack_caesar",
        "description": "Rank candidate Caesar shifts using English chi-squared frequency scoring.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ciphertext": {"type": "string", "description": "Caesar-encoded ciphertext."},
                "top_k": {"type": "integer", "description": "Number of best guesses to return (default 5)."},
            },
            "required": ["ciphertext"],
        },
    },
    {
        "name": "generate_cipher_puzzle",
        "description": "Create an educational puzzle sheet with ciphertext, progressive hints, and solution metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plaintext": {"type": "string", "description": "Secret message to turn into a puzzle."},
                "cipher": {"type": "string", "enum": list(SUPPORTED_CIPHERS)},
                "key": {"description": "Cipher key."},
                "difficulty": {"type": "string", "enum": ["beginner", "intermediate", "challenge"]},
            },
            "required": ["plaintext", "cipher"],
        },
    },
]


def _caesar(text: str, shift: int, decode: bool = False) -> str:
    s = (-shift if decode else shift) % 26
    out: list[str] = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 + s) % 26 + 65))
        elif "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 + s) % 26 + 97))
        else:
            out.append(ch)
    return "".join(out)


def _atbash(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr(90 - (ord(ch) - 65)))
        elif "a" <= ch <= "z":
            out.append(chr(122 - (ord(ch) - 97)))
        else:
            out.append(ch)
    return "".join(out)


def _vigenere(text: str, key: str, decode: bool = False) -> str:
    letters = [ch.upper() for ch in key if ch.isalpha()]
    if not letters:
        raise ValueError("Vigenere key must contain at least one letter.")
    out: list[str] = []
    ki = 0
    for ch in text:
        if ch.isalpha():
            shift = ord(letters[ki % len(letters)]) - 65
            if decode:
                shift = -shift
            base = 65 if ch.isupper() else 97
            out.append(chr((ord(ch) - base + shift) % 26 + base))
            ki += 1
        else:
            out.append(ch)
    return "".join(out)


def _rail_fence(text: str, rails: int, decode: bool = False) -> str:
    if rails < 2 or rails > 20:
        raise ValueError("Rail Fence key must be an integer between 2 and 20.")
    n = len(text)
    if n <= 1 or rails >= n:
        return text
    pattern: list[int] = []
    r, step = 0, 1
    for _ in range(n):
        pattern.append(r)
        if r == 0:
            step = 1
        elif r == rails - 1:
            step = -1
        r += step
    if not decode:
        buckets: list[list[str]] = [[] for _ in range(rails)]
        for ch, rail in zip(text, pattern):
            buckets[rail].append(ch)
        return "".join("".join(b) for b in buckets)
    counts = Counter(pattern)
    sliced: list[list[str]] = []
    pos = 0
    for rail in range(rails):
        cnt = counts[rail]
        sliced.append(list(text[pos : pos + cnt]))
        pos += cnt
    idxs = [0] * rails
    out: list[str] = []
    for rail in pattern:
        out.append(sliced[rail][idxs[rail]])
        idxs[rail] += 1
    return "".join(out)


def _playfair_square(key: str) -> tuple[list[list[str]], dict[str, tuple[int, int]]]:
    seen: list[str] = []
    for ch in (key + ALPHABET).upper():
        if not ch.isalpha():
            continue
        mapped = "I" if ch == "J" else ch
        if mapped not in seen:
            seen.append(mapped)
    grid = [seen[i * 5 : (i + 1) * 5] for i in range(5)]
    pos = {grid[r][c]: (r, c) for r in range(5) for c in range(5)}
    return grid, pos


def _playfair(text: str, key: str, decode: bool = False) -> str:
    if not any(ch.isalpha() for ch in key):
        raise ValueError("Playfair key must contain at least one letter.")
    grid, pos = _playfair_square(key)
    cleaned = [("I" if ch.upper() == "J" else ch.upper()) for ch in text if ch.isalpha()]
    pairs: list[tuple[str, str]] = []
    i = 0
    if not decode:
        while i < len(cleaned):
            a = cleaned[i]
            if i + 1 < len(cleaned):
                b = cleaned[i + 1]
                if a == b:
                    pairs.append((a, "X"))
                    i += 1
                else:
                    pairs.append((a, b))
                    i += 2
            else:
                pairs.append((a, "X"))
                i += 1
    else:
        if len(cleaned) % 2 == 1:
            cleaned.append("X")
        for j in range(0, len(cleaned), 2):
            pairs.append((cleaned[j], cleaned[j + 1]))

    delta = -1 if decode else 1
    out: list[str] = []
    for a, b in pairs:
        ra, ca = pos[a]
        rb, cb = pos[b]
        if ra == rb:
            out.append(grid[ra][(ca + delta) % 5] + grid[rb][(cb + delta) % 5])
        elif ca == cb:
            out.append(grid[(ra + delta) % 5][ca] + grid[(rb + delta) % 5][cb])
        else:
            out.append(grid[ra][cb] + grid[rb][ca])
    return "".join(out)


def transform_cipher(
    cipher: str,
    text: str,
    mode: str = "encode",
    key: Any = None,
) -> dict[str, Any]:
    """Encode or decode text using the chosen classical cipher."""
    ctype = cipher.strip().lower().replace("-", "_")
    if ctype not in SUPPORTED_CIPHERS:
        raise ValueError(f"Unsupported cipher {cipher!r}. Choose from {SUPPORTED_CIPHERS}.")
    mdir = mode.strip().lower()
    if mdir not in ("encode", "decode"):
        raise ValueError("mode must be 'encode' or 'decode'.")
    is_decode = mdir == "decode"

    if ctype == "caesar":
        shift = int(3 if key is None else key)
        result = _caesar(text, shift, decode=is_decode)
        used_key: Any = shift % 26
    elif ctype == "atbash":
        result = _atbash(text)
        used_key = "mirror"
    elif ctype == "vigenere":
        vkey = str("KEY" if key is None else key)
        result = _vigenere(text, vkey, decode=is_decode)
        used_key = "".join(ch.upper() for ch in vkey if ch.isalpha())
    elif ctype == "rail_fence":
        rails = int(3 if key is None else key)
        result = _rail_fence(text, rails, decode=is_decode)
        used_key = rails
    else:
        pkey = str("MONARCHY" if key is None else key)
        result = _playfair(text, pkey, decode=is_decode)
        used_key = "".join(ch.upper() for ch in pkey if ch.isalpha())

    return {
        "cipher": ctype,
        "mode": mdir,
        "key": used_key,
        "input": text,
        "output": result,
    }


def _chi_squared_score(text: str) -> float:
    letters = [ch.upper() for ch in text if ch.isalpha()]
    total = len(letters)
    if total == 0:
        return 1e9
    counts = Counter(letters)
    score = 0.0
    for ch in ALPHABET:
        expected = total * EN_FREQ[ch]
        observed = counts.get(ch, 0)
        score += ((observed - expected) ** 2) / expected
    return score


def analyze_frequency(text: str, top_n: int = 8) -> dict[str, Any]:
    """Compute letter frequencies, ASCII bar chart, Index of Coincidence, and top bigrams."""
    letters = [ch.upper() for ch in text if ch.isalpha()]
    total = len(letters)
    counts = Counter(letters)
    if total >= 2:
        ioc = sum(c * (c - 1) for c in counts.values()) / (total * (total - 1))
    else:
        ioc = 0.0
    bigrams = Counter("".join(letters[i : i + 2]) for i in range(max(0, total - 1)))
    max_pct = max((counts.get(ch, 0) / max(1, total) for ch in ALPHABET), default=0.0)
    chart_lines: list[str] = []
    distribution: dict[str, dict[str, Any]] = {}
    for ch in ALPHABET:
        cnt = counts.get(ch, 0)
        pct = cnt / total if total else 0.0
        distribution[ch] = {"count": cnt, "ratio": round(pct, 4)}
        if cnt > 0:
            bar_len = max(1, round((pct / max_pct) * 20)) if max_pct > 0 else 0
            chart_lines.append(f"{ch}: {'#' * bar_len} ({cnt}, {pct * 100:.1f}%)")
    likely = "monoalphabetic_or_plaintext" if ioc >= 0.055 else "polyalphabetic_or_random"
    return {
        "letter_count": total,
        "unique_letters": len(counts),
        "index_of_coincidence": round(ioc, 4),
        "cipher_hint": likely,
        "top_bigrams": [{"bigram": bg, "count": c} for bg, c in bigrams.most_common(top_n)],
        "distribution": distribution,
        "ascii_chart": "\n".join(chart_lines),
    }


def crack_caesar(ciphertext: str, top_k: int = 5) -> dict[str, Any]:
    """Rank all 26 Caesar shifts using English chi-squared goodness-of-fit."""
    if top_k < 1 or top_k > 26:
        raise ValueError("top_k must be between 1 and 26.")
    candidates: list[dict[str, Any]] = []
    for shift in range(26):
        decoded = _caesar(ciphertext, shift, decode=True)
        score = _chi_squared_score(decoded)
        candidates.append({"shift": shift, "chi_squared": round(score, 2), "plaintext": decoded})
    candidates.sort(key=lambda row: row["chi_squared"])
    return {
        "ciphertext": ciphertext,
        "best_shift": candidates[0]["shift"],
        "best_guess": candidates[0]["plaintext"],
        "candidates": candidates[:top_k],
    }


def generate_cipher_puzzle(
    plaintext: str,
    cipher: str,
    key: Any = None,
    difficulty: str = "beginner",
) -> dict[str, Any]:
    """Bundle a classical cipher message into an educational puzzle with a hint ladder."""
    diff = difficulty.strip().lower()
    if diff not in ("beginner", "intermediate", "challenge"):
        raise ValueError("difficulty must be beginner, intermediate, or challenge.")
    encoded = transform_cipher(cipher=cipher, text=plaintext, mode="encode", key=key)
    freq = analyze_frequency(encoded["output"], top_n=4)
    hints = [
        f"Level 1: Cipher family is '{encoded['cipher']}' ({freq['cipher_hint'].replace('_', ' ')}).",
        f"Level 2: Index of Coincidence is {freq['index_of_coincidence']}; letter count is {freq['letter_count']}.",
        f"Level 3: Key clue -> length/value starts with '{str(encoded['key'])[0]}'.",
    ]
    if diff == "challenge":
        hints = hints[:2]
    elif diff == "beginner":
        hints.append(f"Level 4: Exact key is {encoded['key']!r}.")
    return {
        "difficulty": diff,
        "cipher": encoded["cipher"],
        "ciphertext": encoded["output"],
        "hint_ladder": hints,
        "solution": plaintext,
        "key": encoded["key"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding cipher puzzle function."""
    args = arguments or {}
    if name == "transform_cipher":
        return transform_cipher(
            cipher=str(args["cipher"]),
            text=str(args["text"]),
            mode=str(args.get("mode", "encode")),
            key=args.get("key"),
        )
    if name == "analyze_frequency":
        return analyze_frequency(text=str(args["text"]), top_n=int(args.get("top_n", 8)))
    if name == "crack_caesar":
        return crack_caesar(ciphertext=str(args["ciphertext"]), top_k=int(args.get("top_k", 5)))
    if name == "generate_cipher_puzzle":
        return generate_cipher_puzzle(
            plaintext=str(args["plaintext"]),
            cipher=str(args["cipher"]),
            key=args.get("key"),
            difficulty=str(args.get("difficulty", "beginner")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classical Cipher & Educational Puzzle Studio CLI")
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
