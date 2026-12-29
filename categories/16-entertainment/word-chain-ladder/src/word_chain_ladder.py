"""Pure-Python BFS word-ladder solver, single/multi-word anagram finder, pangram checker, and puzzle pack builder."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-word-chain-ladder"

ALPHABET_SET = set("abcdefghijklmnopqrstuvwxyz")

DEFAULT_LEXICON: tuple[str, ...] = (
    # Classic 3-letter & 4-letter ladder sets + anagram sets.
    "CAT", "COT", "COG", "DOG", "DOT", "HOT", "HAT", "BAT", "BAG", "BIG", "BIT", "SIT", "SAT", "MAT", "MAN", "MAP",
    "PAN", "PEN", "TEN", "HEN", "MEN", "RUN", "SUN", "FUN", "FAN", "CAN", "CAP", "TAP", "TOP", "TIP", "TIN", "PIN",
    "HIT", "PIT", "PAT", "RAT", "RAG", "TAG", "LOG", "FOG", "HOG", "JOG", "BAR", "CAR", "FAR", "JAR", "TAR", "WAR",
    "COLD", "CORD", "CARD", "WARD", "WARM", "WORM", "WORD", "WORK", "FORK", "FORM", "FARM", "HARM", "HARD", "HAND",
    "HEAD", "HEAL", "TEAL", "TELL", "TALL", "TAIL", "FAIL", "FALL", "BALL", "CALL", "WALL", "WALK", "TALK", "TASK",
    "MASK", "MARE", "CARE", "CORE", "MORE", "SORE", "SORT", "PORT", "PART", "PARK", "DARK", "BARK", "LARK", "MARK",
    "MAKE", "LAKE", "TAKE", "CAKE", "BAKE", "WAKE", "WAVE", "SAVE", "SAFE", "SANE", "LANE", "LINE", "LIME", "TIME",
    "TIDE", "RIDE", "SIDE", "WIDE", "WIND", "MIND", "FIND", "KIND", "KING", "RING", "SING", "SONG", "LONG", "LONE",
    "LOVE", "DOVE", "MOVE", "MORE", "HOME", "COME", "SOME", "DOME", "BONE", "TONE", "CONE", "DONE", "GONE", "NONE",
    "LEAD", "LOAD", "ROAD", "READ", "REAL", "DEAL", "MEAL", "SEAL", "SEAT", "HEAT", "BEAT", "BOAT", "COAT", "GOAT",
    "GOLD", "BOLD", "FOLD", "HOLD", "SOLD", "TOLD", "MOLD", "MILD", "WILD", "WILL", "HILL", "FILL", "MILL", "BILL",
    "PLAY", "PLAN", "CLAN", "CLAY", "GRAY", "TRAY", "PRAY", "STAY", "STAR", "STIR", "SHIP", "SHOP", "STOP", "STEP",
    "FAST", "LAST", "CAST", "PAST", "EAST", "WEST", "REST", "BEST", "TEST", "NEST", "NEXT", "TEXT", "TENT", "SENT",
    "LIST", "MIST", "FIST", "FISH", "WISH", "DISH", "DASH", "CASH", "WASH", "PATH", "MATH", "BATH", "BOTH", "MOTH",
    # Anagram-rich words.
    "LISTEN", "SILENT", "ENLIST", "TINSEL", "INLETS", "EARTH", "HEART", "HATER", "RATHE", "STONE", "NOTES", "TONES",
    "ONSET", "PARSE", "SPARE", "SPEAR", "REAPS", "PEARS", "ALERT", "ALTER", "LATER", "TRACE", "CRATE", "REACT",
    "CATER", "ANGEL", "ANGLE", "GLEAN", "ARC", "ACT", "ART", "RAT", "TAR", "TEA", "EAT", "ATE", "SEA", "EAR",
    "ARE", "ERA", "NIGHT", "THING", "EVIL", "VILE", "LIVE", "VEIL", "ELVIS", "LIVES", "DUSTY", "STUDY", "BRAG",
    "GRAB", "FLOW", "WOLF", "FOWL", "STOP", "POST", "POTS", "OPTS", "TOPS", "SPOT", "STAR", "RATS", "TARS", "ARTS",
    "TEAM", "MEAT", "MATE", "TAME", "READ", "DEAR", "DARE", "ITEM", "MITE", "TIME", "EMIT", "NODE", "DONE", "CODE",
    "DECO", "LOOP", "POOL", "FIRE", "LIFE", "FILE", "RING", "GRIN", "SEED", "DEED", "NOTE", "TONE", "SAVE", "VASE",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_word_ladder",
        "description": "Find the shortest one-letter substitution ladder between two equal-length words via BFS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string", "description": "Starting word (e.g. COLD)."},
                "goal": {"type": "string", "description": "Target word (e.g. WARM)."},
                "word_list": {"type": "array", "items": {"type": "string"}, "description": "Optional custom dictionary."},
            },
            "required": ["start", "goal"],
        },
    },
    {
        "name": "find_anagrams",
        "description": "Find exact single-word anagrams and optional two-word anagram pairs from a dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "phrase": {"type": "string", "description": "Source word or phrase."},
                "word_list": {"type": "array", "items": {"type": "string"}, "description": "Optional custom dictionary."},
                "include_pairs": {"type": "boolean", "description": "Search two-word anagram combinations (default true)."},
                "max_pairs": {"type": "integer", "description": "Maximum pairs to return (default 10)."},
            },
            "required": ["phrase"],
        },
    },
    {
        "name": "check_word_properties",
        "description": "Check pangram, perfect pangram, isogram, palindrome, and letter-frequency stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Word or sentence to analyze."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "generate_daily_pack",
        "description": "Generate a deterministic seeded daily word-puzzle pack with a word ladder and anagram challenge.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "integer", "description": "Day seed integer (default 20260101)."},
                "word_list": {"type": "array", "items": {"type": "string"}, "description": "Optional dictionary."},
            },
        },
    },
]


def _clean_alpha(text: str) -> str:
    return "".join(ch.upper() for ch in text if ch.isalpha())


def solve_word_ladder(
    start: str,
    goal: str,
    word_list: list[str] | None = None,
) -> dict[str, Any]:
    """Find the shortest BFS word ladder changing one letter per step."""
    src = _clean_alpha(start)
    dst = _clean_alpha(goal)
    if not src or not dst:
        raise ValueError("start and goal must contain alphabetic letters.")
    if len(src) != len(dst):
        raise ValueError(f"start ({len(src)}) and goal ({len(dst)}) must have equal length.")
    length = len(src)
    vocab = {_clean_alpha(w) for w in (word_list if word_list is not None else DEFAULT_LEXICON)}
    vocab = {w for w in vocab if len(w) == length}
    vocab.add(src)
    vocab.add(dst)

    if src == dst:
        return {"solvable": True, "length": 0, "path": [src], "visited_count": 1}

    buckets: dict[str, list[str]] = defaultdict(list)
    for w in sorted(vocab):
        for i in range(length):
            key = w[:i] + "*" + w[i + 1 :]
            buckets[key].append(w)

    queue: deque[str] = deque([src])
    parent: dict[str, str | None] = {src: None}
    while queue:
        curr = queue.popleft()
        for i in range(length):
            key = curr[:i] + "*" + curr[i + 1 :]
            for nxt in buckets.get(key, []):
                if nxt in parent:
                    continue
                parent[nxt] = curr
                if nxt == dst:
                    path: list[str] = []
                    node: str | None = dst
                    while node is not None:
                        path.append(node)
                        node = parent[node]
                    path.reverse()
                    return {
                        "solvable": True,
                        "length": len(path) - 1,
                        "path": path,
                        "visited_count": len(parent),
                    }
                queue.append(nxt)
    return {
        "solvable": False,
        "length": None,
        "path": [],
        "visited_count": len(parent),
    }


def _counter_subtract(outer: Counter[str], inner: Counter[str]) -> Counter[str] | None:
    rem: Counter[str] = Counter()
    for ch, cnt in outer.items():
        left = cnt - inner.get(ch, 0)
        if left < 0:
            return None
        if left > 0:
            rem[ch] = left
    for ch in inner:
        if inner[ch] > outer.get(ch, 0):
            return None
    return rem


def find_anagrams(
    phrase: str,
    word_list: list[str] | None = None,
    include_pairs: bool = True,
    max_pairs: int = 10,
) -> dict[str, Any]:
    """Find exact single-word anagrams and optional two-word anagram combinations."""
    clean = _clean_alpha(phrase)
    if not clean:
        raise ValueError("phrase must contain at least one letter.")
    target_sig = "".join(sorted(clean))
    target_counter = Counter(clean)
    vocab = sorted({_clean_alpha(w) for w in (word_list if word_list is not None else DEFAULT_LEXICON) if _clean_alpha(w)})

    by_sig: dict[str, list[str]] = defaultdict(list)
    for w in vocab:
        by_sig["".join(sorted(w))].append(w)

    single = [w for w in by_sig.get(target_sig, []) if w != clean]
    pairs: list[list[str]] = []
    if include_pairs and len(clean) >= 4:
        seen_pairs: set[tuple[str, str]] = set()
        for w in vocab:
            if len(w) >= len(clean):
                continue
            rem = _counter_subtract(target_counter, Counter(w))
            if rem is None or not rem:
                continue
            rem_sig = "".join(sorted(rem.elements()))
            for partner in by_sig.get(rem_sig, []):
                pair_key = tuple(sorted((w, partner)))
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)
                pairs.append(list(pair_key))
                if len(pairs) >= max_pairs:
                    break
            if len(pairs) >= max_pairs:
                break

    return {
        "input": phrase,
        "normalized": clean,
        "signature": target_sig,
        "single_anagrams": single,
        "two_word_anagrams": pairs,
    }


def check_word_properties(text: str) -> dict[str, Any]:
    """Analyze text for pangram, perfect pangram, isogram, palindrome, and missing letters."""
    letters_only = [ch.lower() for ch in text if ch.isalpha()]
    if not letters_only:
        raise ValueError("text must contain at least one alphabetic letter.")
    counts = Counter(letters_only)
    present = set(counts.keys())
    missing = sorted(ALPHABET_SET - present)
    is_pangram = len(missing) == 0
    is_perfect_pangram = is_pangram and len(letters_only) == 26
    is_isogram = all(cnt == 1 for cnt in counts.values())
    is_palindrome = letters_only == letters_only[::-1]
    return {
        "text": text,
        "letter_count": len(letters_only),
        "unique_letter_count": len(present),
        "is_pangram": is_pangram,
        "is_perfect_pangram": is_perfect_pangram,
        "is_isogram": is_isogram,
        "is_palindrome": is_palindrome,
        "missing_alphabet_letters": missing,
        "top_letters": [{"letter": ch, "count": cnt} for ch, cnt in counts.most_common(5)],
    }


def generate_daily_pack(seed: int = 20260101, word_list: list[str] | None = None) -> dict[str, Any]:
    """Build a deterministic daily word-puzzle pack with a word ladder and anagram group."""
    rng = random.Random(seed)
    vocab = sorted({_clean_alpha(w) for w in (word_list if word_list is not None else DEFAULT_LEXICON) if _clean_alpha(w)})
    four_letter = [w for w in vocab if len(w) == 4]
    ladder_challenge: dict[str, Any] = {"available": False}
    for _ in range(40):
        if len(four_letter) < 2:
            break
        s, g = rng.sample(four_letter, k=2)
        sol = solve_word_ladder(s, g, word_list=vocab)
        if sol["solvable"] and 2 <= sol["length"] <= 6:
            ladder_challenge = {
                "available": True,
                "start": s,
                "goal": g,
                "par_steps": sol["length"],
                "solution_path": sol["path"],
            }
            break

    sig_groups: dict[str, list[str]] = defaultdict(list)
    for w in vocab:
        sig_groups["".join(sorted(w))].append(w)
    anagram_sets = [grp for grp in sig_groups.values() if len(grp) >= 2 and len(grp[0]) >= 4]
    anagram_challenge: dict[str, Any] = {"available": False}
    if anagram_sets:
        chosen = rng.choice(sorted(anagram_sets, key=lambda x: x[0]))
        letters = list(chosen[0])
        rng.shuffle(letters)
        anagram_challenge = {
            "available": True,
            "scrambled": "".join(letters),
            "word_length": len(chosen[0]),
            "answer_count": len(chosen),
            "answers": chosen,
        }

    return {
        "seed": seed,
        "ladder_puzzle": ladder_challenge,
        "anagram_puzzle": anagram_challenge,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding word puzzle function."""
    args = arguments or {}
    if name == "solve_word_ladder":
        return solve_word_ladder(
            start=str(args["start"]),
            goal=str(args["goal"]),
            word_list=args.get("word_list"),
        )
    if name == "find_anagrams":
        return find_anagrams(
            phrase=str(args["phrase"]),
            word_list=args.get("word_list"),
            include_pairs=bool(args.get("include_pairs", True)),
            max_pairs=int(args.get("max_pairs", 10)),
        )
    if name == "check_word_properties":
        return check_word_properties(text=str(args["text"]))
    if name == "generate_daily_pack":
        return generate_daily_pack(seed=int(args.get("seed", 20260101)), word_list=args.get("word_list"))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Word Ladder & Anagram Puzzle Engine CLI")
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
