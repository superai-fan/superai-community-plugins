"""Pure Python 3.12 stdlib bilingual wordplay, palindrome, anagram, and puzzle lab."""

from __future__ import annotations

import argparse
import json
import random
import re
import unicodedata
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-anagram-word-lab"
ALPHABET = "abcdefghijklmnopqrstuvwxyz"

BUILTIN_WORDS: tuple[str, ...] = (
    "listen", "silent", "enlist", "inlets", "tinsel",
    "earth", "heart", "hater", "rathe",
    "stone", "notes", "tones", "onset", "steno",
    "spare", "spear", "parse", "pears", "reaps",
    "angle", "angel", "glean",
    "alert", "alter", "later",
    "aster", "rates", "stare", "tears", "tares",
    "bread", "beard", "bared", "debar",
    "caret", "cater", "crate", "react", "trace",
    "cloud", "could",
    "dairy", "diary",
    "elbow", "below",
    "night", "thing",
    "peach", "cheap",
    "plate", "petal", "pleat", "leapt",
    "saver", "avers", "raves",
    "smile", "limes", "miles", "slime",
    "split", "spilt",
    "state", "taste",
    "table", "bleat",
    "trail", "trial",
    "planet", "stream", "master", "garden", "danger", "ranged",
    "puzzle", "rhythm", "bridge", "beacon", "mirror", "cipher",
)

BUILTIN_HINTS: dict[str, str] = {
    "listen": "Pay attention with your ears",
    "silent": "Completely quiet",
    "enlist": "Sign up to join",
    "earth": "The planet we live on",
    "heart": "Organ that pumps blood",
    "stone": "A small rock",
    "notes": "Short written reminders",
    "tones": "Musical pitches or shades",
    "spare": "Extra or unused",
    "spear": "Long pointed weapon",
    "parse": "Analyze text structure",
    "angle": "Space between two intersecting lines",
    "angel": "Winged celestial messenger",
    "alert": "Watchful and ready",
    "alter": "Change slightly",
    "later": "At a future time",
    "stare": "Look fixedly",
    "react": "Respond to a stimulus",
    "trace": "Follow an outline or path",
    "cloud": "Vapor floating in the sky",
    "diary": "Personal daily journal",
    "night": "Dark hours after sunset",
    "plate": "Flat dish for serving food",
    "petal": "Colored leaf of a flower",
    "smile": "Happy facial expression",
    "table": "Flat-topped piece of furniture",
    "trail": "Path through a forest",
    "planet": "Body orbiting a star",
    "stream": "Small flowing river",
    "garden": "Plot for flowers or vegetables",
    "mirror": "Surface that reflects an image",
    "cipher": "Secret coding method",
    "beacon": "Guiding light or signal",
    "bridge": "Structure spanning a gap",
    "puzzle": "Game that tests ingenuity",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_palindrome",
        "description": "Check EN/ZH character, word, or strict palindromes with mismatch details and near-palindrome repair.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string"},
                "mode": {"type": "string", "enum": ["char", "word", "strict"], "default": "char"},
            },
        },
    },
    {
        "name": "find_anagrams",
        "description": "Verify exact anagrams, group word families, or find sub-anagrams from a letter bank.",
        "inputSchema": {
            "type": "object",
            "required": ["source"],
            "properties": {
                "source": {"type": "string"},
                "target": {"type": "string"},
                "candidates": {"type": "array", "items": {"type": "string"}},
                "include_subanagrams": {"type": "boolean", "default": False},
                "min_length": {"type": "integer", "minimum": 1, "maximum": 20, "default": 3},
            },
        },
    },
    {
        "name": "check_word_constraints",
        "description": "Audit text for pangram, lipogram, isogram, abecedarian order, and simple end-rhyme groups.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {"type": "string"},
                "banned_letters": {"type": "array", "items": {"type": "string"}, "default": []},
                "rhyme_words": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "generate_word_puzzle",
        "description": "Generate deterministic anagram scrambles, hints, and letter-wheel challenges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "array", "items": {"type": "string"}},
                "count": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
                "min_length": {"type": "integer", "minimum": 3, "maximum": 12, "default": 5},
                "seed": {"type": "integer", "default": 42},
                "puzzle_type": {"type": "string", "enum": ["scramble", "wheel", "both"], "default": "both"},
            },
        },
    },
]


def _normalize_chars(text: str, keep_case_and_punct: bool = False) -> str:
    if keep_case_and_punct:
        return text
    out: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat[0] in {"L", "N"}:
            out.append(ch.lower())
    return "".join(out)


def _normalize_words(text: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[^\s\.,!?;:，。！？；：“”\"'（）()\-]+", text) if w]


def _near_palindrome_fix(seq: str) -> dict[str, Any]:
    left, right = 0, len(seq) - 1
    while left < right and seq[left] == seq[right]:
        left += 1
        right -= 1
    if left >= right:
        return {"can_fix_with_one_deletion": False, "remove_index": None, "remove_char": None}
    skip_left = seq[left + 1 : right + 1]
    if skip_left == skip_left[::-1]:
        return {"can_fix_with_one_deletion": True, "remove_index": left, "remove_char": seq[left]}
    skip_right = seq[left:right]
    if skip_right == skip_right[::-1]:
        return {"can_fix_with_one_deletion": True, "remove_index": right, "remove_char": seq[right]}
    return {"can_fix_with_one_deletion": False, "remove_index": None, "remove_char": None}


def check_palindrome(text: str, mode: str = "char") -> dict[str, Any]:
    """Verify whether EN/ZH text is a palindrome at character, word, or strict level."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    if mode not in {"char", "word", "strict"}:
        raise ValueError("mode must be 'char', 'word', or 'strict'.")
    if mode == "word":
        tokens = _normalize_words(text)
        rev = list(reversed(tokens))
        is_pal = tokens == rev
        mismatches = [
            {"index": i, "left": tokens[i], "right": rev[i]}
            for i in range(len(tokens) // 2)
            if tokens[i] != rev[i]
        ]
        return {
            "mode": mode,
            "is_palindrome": is_pal,
            "normalized_length": len(tokens),
            "normalized": " ".join(tokens),
            "reversed": " ".join(rev),
            "mismatches": mismatches,
            "near_palindrome": {"can_fix_with_one_deletion": False} if is_pal else _near_palindrome_fix("".join(tokens)),
        }
    norm = _normalize_chars(text, keep_case_and_punct=(mode == "strict"))
    rev = norm[::-1]
    is_pal = norm == rev
    mismatches = [
        {"index": i, "left": norm[i], "right": rev[i]}
        for i in range(len(norm) // 2)
        if norm[i] != rev[i]
    ]
    return {
        "mode": mode,
        "is_palindrome": is_pal,
        "normalized_length": len(norm),
        "normalized": norm,
        "reversed": rev,
        "mismatches": mismatches,
        "near_palindrome": {"can_fix_with_one_deletion": False} if is_pal else _near_palindrome_fix(norm),
    }


def _letter_counter(text: str) -> Counter[str]:
    return Counter(_normalize_chars(text))


def _can_build(word_cnt: Counter[str], bank_cnt: Counter[str]) -> bool:
    return all(cnt <= bank_cnt[ch] for ch, cnt in word_cnt.items())


def find_anagrams(
    source: str,
    target: str | None = None,
    candidates: list[str] | None = None,
    include_subanagrams: bool = False,
    min_length: int = 3,
) -> dict[str, Any]:
    """Compare anagrams, group families, or discover letter-bank sub-anagrams."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string.")
    if not (1 <= min_length <= 20):
        raise ValueError("min_length must be between 1 and 20.")
    src_norm = _normalize_chars(source)
    src_cnt = Counter(src_norm)
    result: dict[str, Any] = {
        "source": source,
        "normalized": src_norm,
        "letter_count": len(src_norm),
        "signature": "".join(sorted(src_norm)),
    }
    if target is not None:
        tgt_norm = _normalize_chars(target)
        tgt_cnt = Counter(tgt_norm)
        missing = sorted((src_cnt - tgt_cnt).elements())
        extra = sorted((tgt_cnt - src_cnt).elements())
        result["comparison"] = {
            "target": target,
            "is_anagram": src_cnt == tgt_cnt,
            "missing_from_target": missing,
            "extra_in_target": extra,
        }
    pool = candidates if candidates is not None else list(BUILTIN_WORDS)
    exact: list[str] = []
    subs: list[str] = []
    seen: set[str] = set()
    families: dict[str, list[str]] = defaultdict(list)
    for word in pool:
        wnorm = _normalize_chars(word)
        if not wnorm or wnorm in seen:
            continue
        seen.add(wnorm)
        sig = "".join(sorted(wnorm))
        families[sig].append(word)
        if wnorm == src_norm:
            continue
        wcnt = Counter(wnorm)
        if wcnt == src_cnt:
            exact.append(word)
        elif include_subanagrams and len(wnorm) >= min_length and _can_build(wcnt, src_cnt):
            subs.append(word)
    result["exact_anagrams"] = sorted(exact)
    if include_subanagrams:
        result["sub_anagrams"] = sorted(subs, key=lambda w: (-len(_normalize_chars(w)), w))
    if candidates is not None:
        multi = {sig: sorted(words) for sig, words in families.items() if len(words) >= 2}
        result["anagram_families"] = multi
    return result


def _rhyme_key(word: str) -> str:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return ""
    m = re.search(r"([aeiouy]+[^aeiouy]+e)$", w)
    if m:
        return m.group(1)
    m2 = re.search(r"([aeiouy]+[^aeiouy]*)$", w)
    return m2.group(1) if m2 else w[-2:]


def check_word_constraints(
    text: str,
    banned_letters: list[str] | None = None,
    rhyme_words: list[str] | None = None,
) -> dict[str, Any]:
    """Check pangram, lipogram, isogram, abecedarian order, and simple rhyme groups."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")
    ascii_letters = [ch.lower() for ch in text if "a" <= ch.lower() <= "z"]
    present = set(ascii_letters)
    missing = sorted(set(ALPHABET) - present)
    is_pangram = len(missing) == 0
    is_perfect_pangram = is_pangram and len(ascii_letters) == 26
    cnt = Counter(ascii_letters)
    repeated = {ch: c for ch, c in sorted(cnt.items()) if c > 1}
    is_isogram = len(ascii_letters) > 0 and not repeated

    banned_norm = sorted({ch.lower() for raw in (banned_letters or []) for ch in raw if ch.isalpha()})
    banned_hits = [
        {"letter": ch, "count": text.lower().count(ch)}
        for ch in banned_norm
        if ch in text.lower()
    ]
    words_en = re.findall(r"[A-Za-z]+", text)
    abecedarian_words = [
        w for w in words_en
        if len(w) >= 3 and list(w.lower()) == sorted(w.lower())
    ]
    first_letters = [w[0].lower() for w in words_en]
    is_tautogram = len(first_letters) >= 2 and len(set(first_letters)) == 1

    out: dict[str, Any] = {
        "ascii_letter_count": len(ascii_letters),
        "unique_ascii_letters": len(present),
        "is_pangram": is_pangram,
        "is_perfect_pangram": is_perfect_pangram,
        "missing_letters": missing,
        "is_isogram": is_isogram,
        "repeated_letters": repeated,
        "lipogram_valid": len(banned_hits) == 0,
        "banned_hits": banned_hits,
        "is_tautogram": is_tautogram,
        "abecedarian_words": abecedarian_words,
    }
    if rhyme_words is not None:
        groups: dict[str, list[str]] = defaultdict(list)
        for rw in rhyme_words:
            key = _rhyme_key(rw)
            if key:
                groups[key].append(rw)
        out["rhyme_groups"] = {k: v for k, v in sorted(groups.items()) if len(v) >= 2}
    return out


def _scramble_word(word: str, rng: random.Random) -> str:
    chars = list(word.lower())
    if len(set(chars)) <= 1:
        return "".join(chars)
    for _ in range(12):
        rng.shuffle(chars)
        candidate = "".join(chars)
        if candidate != word.lower():
            return candidate
    return word[1:].lower() + word[0].lower()


def generate_word_puzzle(
    words: list[str] | None = None,
    count: int = 5,
    min_length: int = 5,
    seed: int = 42,
    puzzle_type: str = "both",
) -> dict[str, Any]:
    """Generate deterministic word-scramble and letter-wheel puzzle challenges."""
    if not (1 <= count <= 20):
        raise ValueError("count must be between 1 and 20.")
    if not (3 <= min_length <= 12):
        raise ValueError("min_length must be between 3 and 12.")
    if puzzle_type not in {"scramble", "wheel", "both"}:
        raise ValueError("puzzle_type must be 'scramble', 'wheel', or 'both'.")
    rng = random.Random(seed)
    source_pool = words if words else list(BUILTIN_WORDS)
    filtered = [w for w in dict.fromkeys(source_pool) if len(_normalize_chars(w)) >= min_length]
    if not filtered:
        raise ValueError("No eligible words remain after applying min_length filter.")
    selected = rng.sample(filtered, k=min(count, len(filtered)))

    items: list[dict[str, Any]] = []
    for idx, word in enumerate(selected, start=1):
        norm = _normalize_chars(word)
        entry: dict[str, Any] = {
            "id": idx,
            "answer": word,
            "length": len(norm),
            "hint": BUILTIN_HINTS.get(norm, f"Starts with '{norm[0].upper()}', ends with '{norm[-1].upper()}'."),
        }
        if puzzle_type in {"scramble", "both"}:
            entry["scrambled"] = _scramble_word(norm, rng).upper()
        if puzzle_type in {"wheel", "both"}:
            center = norm[len(norm) // 2]
            outer = sorted(ch for i, ch in enumerate(norm) if i != len(norm) // 2)
            rng.shuffle(outer)
            entry["letter_wheel"] = {
                "center": center.upper(),
                "outer": [ch.upper() for ch in outer],
            }
        items.append(entry)
    return {
        "seed": seed,
        "puzzle_type": puzzle_type,
        "puzzle_count": len(items),
        "puzzles": items,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "check_palindrome":
        return check_palindrome(**args)
    if name == "find_anagrams":
        return find_anagrams(**args)
    if name == "check_word_constraints":
        return check_word_constraints(**args)
    if name == "generate_word_puzzle":
        return generate_word_puzzle(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bilingual Wordplay, Palindrome & Rhymes CLI")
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
