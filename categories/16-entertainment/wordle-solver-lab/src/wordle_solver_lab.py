"""Pure-Python information-theory (Shannon entropy) 5-letter word puzzle solver and benchmark lab."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-wordle-solver-lab"

# Built-in compact 5-letter dictionary for quick demos and default benchmarks.
DEFAULT_WORD_LIST: tuple[str, ...] = (
    "ABIDE", "ACTOR", "ALERT", "AMBER", "ANGLE", "APPLE", "ARENA", "ARGUE", "ARISE", "AUDIO",
    "BASIC", "BEACH", "BERRY", "BLAME", "BLEND", "BOARD", "BRAIN", "BRAVE", "BRICK", "BUILD",
    "CABIN", "CANAL", "CARGO", "CHARM", "CHASE", "CHESS", "CLEAR", "CLOCK", "CLOUD", "COAST",
    "CORAL", "COUNT", "CRANE", "CRISP", "CROWN", "CYCLE", "DANCE", "DELTA", "DEPTH", "DRAFT",
    "DREAM", "DRIFT", "DRIVE", "EARTH", "ELDER", "EMBER", "ENTRY", "EQUAL", "EVENT", "EXACT",
    "FABLE", "FEAST", "FIELD", "FLAME", "FLOAT", "FORCE", "FORGE", "FRAME", "FRESH", "FROST",
    "GHOST", "GIANT", "GLASS", "GLOBE", "GRACE", "GRAIN", "GRAND", "GRANT", "GRAPH", "GREEN",
    "GUIDE", "HAPPY", "HEART", "HORSE", "HOUSE", "IMAGE", "INDEX", "INPUT", "IVORY", "JEWEL",
    "JUDGE", "KNIFE", "LABEL", "LASER", "LATER", "LAYER", "LEARN", "LEMON", "LEVEL", "LIGHT",
    "LOGIC", "LUNAR", "MAGIC", "MAPLE", "MARCH", "MATCH", "METAL", "MINOR", "MODEL", "MONEY",
    "MOUNT", "MUSIC", "NIGHT", "NOBLE", "NORTH", "NOVEL", "OCEAN", "OLIVE", "ORBIT", "ORDER",
    "OTHER", "OUTER", "PAINT", "PANEL", "PAPER", "PARTY", "PEACE", "PEARL", "PHASE", "PIANO",
    "PILOT", "PIXEL", "PLANE", "PLANT", "PLATE", "POINT", "POWER", "PRESS", "PRICE", "PRIDE",
    "PRIME", "PRINT", "PRISM", "PULSE", "QUEEN", "QUICK", "QUIET", "RADIO", "RAISE", "RANGE",
    "RAPID", "RATIO", "REACH", "REACT", "REALM", "RHYME", "RIDGE", "RIVER", "ROBIN", "ROUND",
    "ROUTE", "ROYAL", "SCALE", "SCENE", "SCOPE", "SCORE", "SENSE", "SHADE", "SHAPE", "SHARE",
    "SHARK", "SHARP", "SHEET", "SHELL", "SHIFT", "SHINE", "SHORE", "SHORT", "SIGHT", "SKILL",
    "SLATE", "SLEEP", "SLICE", "SLIDE", "SMART", "SMILE", "SMOKE", "SOLAR", "SOLID", "SOLVE",
    "SOUND", "SOUTH", "SPACE", "SPARK", "SPEAK", "SPEED", "SPICE", "SPIKE", "SPINE", "SPLIT",
    "SPORT", "STAGE", "STAMP", "STAND", "STARE", "START", "STATE", "STEAM", "STEEL", "STONE",
    "STORE", "STORM", "STORY", "STRAP", "STYLE", "SUGAR", "SUITE", "SUPER", "SWEET", "TABLE",
    "TASTE", "TEACH", "THEME", "THICK", "THINK", "THREE", "THROW", "TIGER", "TIMER", "TITLE",
    "TODAY", "TOKEN", "TOPIC", "TORCH", "TOUCH", "TOWER", "TRACE", "TRACK", "TRADE", "TRAIL",
    "TRAIN", "TREAT", "TREND", "TRIAL", "TRIBE", "TRUCK", "TRUST", "TRUTH", "TULIP", "ULTRA",
    "UNION", "UNITY", "UPPER", "URBAN", "USAGE", "VALID", "VALUE", "VALVE", "VERSE", "VIDEO",
    "VIGOR", "VIRUS", "VISIT", "VITAL", "VOICE", "WATCH", "WATER", "WHEEL", "WHERE", "WHICH",
    "WHITE", "WHOLE", "WORLD", "WORTH", "WRITE", "YIELD", "YOUNG", "ZEBRA",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_word_guess",
        "description": "Compute exact duplicate-aware G/Y/B feedback for a guess against a target word.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "guess": {"type": "string", "description": "Guessed word (e.g. CRANE)."},
                "target": {"type": "string", "description": "Hidden target word (e.g. SLATE)."},
            },
            "required": ["guess", "target"],
        },
    },
    {
        "name": "filter_candidates",
        "description": "Filter remaining candidate words using previous {guess, feedback} turns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "history": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {guess, feedback} objects using G/Y/B characters.",
                },
                "candidates": {"type": "array", "items": {"type": "string"}, "description": "Optional word list."},
                "hard_mode": {"type": "boolean", "description": "Enforce hard-mode reuse of revealed greens/yellows."},
            },
            "required": ["history"],
        },
    },
    {
        "name": "rank_entropy_guesses",
        "description": "Rank candidate guesses by Shannon entropy (expected information gain in bits).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "string"}, "description": "Remaining possible answer words."},
                "guess_pool": {"type": "array", "items": {"type": "string"}, "description": "Optional pool of allowed guesses."},
                "top_k": {"type": "integer", "description": "Number of top guesses to return (default 10)."},
            },
        },
    },
    {
        "name": "benchmark_word_solver",
        "description": "Simulate entropy-guided solving across target words and report win rate and guess distribution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {"type": "array", "items": {"type": "string"}, "description": "Target words to solve."},
                "word_list": {"type": "array", "items": {"type": "string"}, "description": "Optional dictionary."},
                "max_attempts": {"type": "integer", "description": "Maximum allowed guesses (default 6)."},
                "hard_mode": {"type": "boolean", "description": "Restrict guesses to consistent candidates only."},
            },
            "required": ["targets"],
        },
    },
]


def _clean_word(word: str) -> str:
    cleaned = word.strip().upper()
    if not cleaned.isalpha() or len(cleaned) < 2:
        raise ValueError(f"Invalid word {word!r}: must contain only letters and length >= 2.")
    return cleaned


def _compute_pattern(guess: str, target: str) -> str:
    n = len(target)
    result = ["B"] * n
    remaining: dict[str, int] = {}
    for i in range(n):
        if guess[i] == target[i]:
            result[i] = "G"
        else:
            remaining[target[i]] = remaining.get(target[i], 0) + 1
    for i in range(n):
        if result[i] == "B":
            ch = guess[i]
            if remaining.get(ch, 0) > 0:
                result[i] = "Y"
                remaining[ch] -= 1
    return "".join(result)


def score_word_guess(guess: str, target: str) -> dict[str, Any]:
    """Compute exact duplicate-aware G/Y/B feedback pattern and emoji summary."""
    g = _clean_word(guess)
    t = _clean_word(target)
    if len(g) != len(t):
        raise ValueError(f"Guess length ({len(g)}) must match target length ({len(t)}).")
    pattern = _compute_pattern(g, t)
    emoji_map = {"G": "🟩", "Y": "🟨", "B": "⬜"}
    return {
        "guess": g,
        "target": t,
        "pattern": pattern,
        "solved": pattern == "G" * len(t),
        "greens": pattern.count("G"),
        "yellows": pattern.count("Y"),
        "grays": pattern.count("B"),
        "tiles": "".join(emoji_map[ch] for ch in pattern),
    }


def _satisfies_hard_mode(word: str, guess: str, pattern: str) -> bool:
    for i, (g_ch, pat) in enumerate(zip(guess, pattern)):
        if pat == "G" and word[i] != g_ch:
            return False
    min_counts: Counter[str] = Counter()
    for g_ch, pat in zip(guess, pattern):
        if pat in ("G", "Y"):
            min_counts[g_ch] += 1
    word_counts = Counter(word)
    return all(word_counts[ch] >= needed for ch, needed in min_counts.items())


def filter_candidates(
    history: list[dict[str, str]],
    candidates: list[str] | None = None,
    hard_mode: bool = False,
) -> dict[str, Any]:
    """Filter candidate words matching all historical {guess, feedback} observations."""
    pool = sorted({_clean_word(w) for w in (candidates if candidates is not None else list(DEFAULT_WORD_LIST))})
    if not pool:
        raise ValueError("candidates list cannot be empty.")
    word_len = len(pool[0])
    filtered = [w for w in pool if len(w) == word_len]
    for turn in history:
        guess = _clean_word(str(turn["guess"]))
        pattern = str(turn["feedback"]).strip().upper()
        if len(guess) != word_len or len(pattern) != word_len:
            raise ValueError(f"History turn length mismatch for {guess!r} / {pattern!r} (expected {word_len}).")
        if any(ch not in "GYB" for ch in pattern):
            raise ValueError(f"Feedback must contain only G, Y, B characters, got {pattern!r}.")
        next_filtered: list[str] = []
        for cand in filtered:
            if _compute_pattern(guess, cand) != pattern:
                continue
            if hard_mode and not _satisfies_hard_mode(cand, guess, pattern):
                continue
            next_filtered.append(cand)
        filtered = next_filtered
    return {
        "history_turns": len(history),
        "hard_mode": hard_mode,
        "remaining_count": len(filtered),
        "remaining_candidates": filtered,
        "solved_uniquely": len(filtered) == 1,
    }


def _entropy_of_guess(guess: str, candidates: list[str]) -> tuple[float, int, int]:
    buckets: Counter[str] = Counter()
    for target in candidates:
        buckets[_compute_pattern(guess, target)] += 1
    total = len(candidates)
    ent = 0.0
    for count in buckets.values():
        p = count / total
        ent -= p * math.log2(p)
    largest_bucket = max(buckets.values()) if buckets else 0
    return ent, len(buckets), largest_bucket


def rank_entropy_guesses(
    candidates: list[str] | None = None,
    guess_pool: list[str] | None = None,
    top_k: int = 10,
) -> dict[str, Any]:
    """Rank possible guesses by Shannon entropy (expected bits of information gain)."""
    if top_k < 1:
        raise ValueError("top_k must be >= 1.")
    cand_list = sorted({_clean_word(w) for w in (candidates if candidates is not None else list(DEFAULT_WORD_LIST))})
    if not cand_list:
        raise ValueError("candidates cannot be empty.")
    word_len = len(cand_list[0])
    cand_list = [w for w in cand_list if len(w) == word_len]
    cand_set = set(cand_list)
    if guess_pool is not None:
        pool = sorted({_clean_word(w) for w in guess_pool if len(_clean_word(w)) == word_len})
    else:
        pool = cand_list
    if not pool:
        raise ValueError("guess_pool cannot be empty.")

    scored: list[dict[str, Any]] = []
    for guess in pool:
        ent, bucket_count, worst_bucket = _entropy_of_guess(guess, cand_list)
        is_answer = guess in cand_set
        expected_remaining = sum(
            (c * c) for c in Counter(_compute_pattern(guess, t) for t in cand_list).values()
        ) / len(cand_list)
        scored.append(
            {
                "guess": guess,
                "entropy_bits": round(ent, 4),
                "pattern_buckets": bucket_count,
                "worst_case_remaining": worst_bucket,
                "expected_remaining": round(expected_remaining, 2),
                "is_possible_answer": is_answer,
            }
        )
    scored.sort(
        key=lambda row: (-row["entropy_bits"], -int(row["is_possible_answer"]), row["expected_remaining"], row["guess"])
    )
    return {
        "candidate_count": len(cand_list),
        "max_possible_bits": round(math.log2(len(cand_list)), 4) if len(cand_list) > 1 else 0.0,
        "recommended": scored[0]["guess"],
        "rankings": scored[:top_k],
    }


def benchmark_word_solver(
    targets: list[str],
    word_list: list[str] | None = None,
    max_attempts: int = 6,
    hard_mode: bool = False,
) -> dict[str, Any]:
    """Run automated entropy-guided simulations over target words."""
    if not targets:
        raise ValueError("targets cannot be empty.")
    if max_attempts < 1 or max_attempts > 12:
        raise ValueError("max_attempts must be between 1 and 12.")
    clean_targets = [_clean_word(t) for t in targets]
    base_pool = sorted({_clean_word(w) for w in (word_list if word_list is not None else list(DEFAULT_WORD_LIST) + clean_targets)})
    word_len = len(clean_targets[0])
    dictionary = [w for w in base_pool if len(w) == word_len]
    if any(len(t) != word_len for t in clean_targets):
        raise ValueError("All target words must share the same length.")

    # Cache the optimal opening word once for speed.
    opener = rank_entropy_guesses(candidates=dictionary, guess_pool=dictionary, top_k=1)["recommended"]
    results: list[dict[str, Any]] = []
    distribution: Counter[str] = Counter()
    wins = 0
    total_guesses_won = 0

    for target in clean_targets:
        remaining = dictionary[:]
        turns: list[dict[str, str]] = []
        solved = False
        for attempt in range(1, max_attempts + 1):
            if attempt == 1:
                guess = opener
            elif len(remaining) <= 2:
                guess = remaining[0]
            else:
                pool = remaining if (hard_mode or len(remaining) <= 30) else dictionary
                guess = rank_entropy_guesses(candidates=remaining, guess_pool=pool, top_k=1)["recommended"]
            pattern = _compute_pattern(guess, target)
            turns.append({"guess": guess, "feedback": pattern})
            if pattern == "G" * word_len:
                solved = True
                wins += 1
                total_guesses_won += attempt
                distribution[str(attempt)] += 1
                break
            remaining = [w for w in remaining if _compute_pattern(guess, w) == pattern]
        if not solved:
            distribution["fail"] += 1
        results.append(
            {
                "target": target,
                "solved": solved,
                "attempts": len(turns),
                "guesses": [t["guess"] for t in turns],
            }
        )

    return {
        "opening_word": opener,
        "target_count": len(clean_targets),
        "dictionary_size": len(dictionary),
        "hard_mode": hard_mode,
        "win_rate": round(wins / len(clean_targets), 4),
        "average_guesses": round(total_guesses_won / max(1, wins), 3) if wins else None,
        "distribution": dict(sorted(distribution.items())),
        "games": results,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding word puzzle solver function."""
    args = arguments or {}
    if name == "score_word_guess":
        return score_word_guess(guess=str(args["guess"]), target=str(args["target"]))
    if name == "filter_candidates":
        return filter_candidates(
            history=list(args["history"]),
            candidates=args.get("candidates"),
            hard_mode=bool(args.get("hard_mode", False)),
        )
    if name == "rank_entropy_guesses":
        return rank_entropy_guesses(
            candidates=args.get("candidates"),
            guess_pool=args.get("guess_pool"),
            top_k=int(args.get("top_k", 10)),
        )
    if name == "benchmark_word_solver":
        return benchmark_word_solver(
            targets=list(args["targets"]),
            word_list=args.get("word_list"),
            max_attempts=int(args.get("max_attempts", 6)),
            hard_mode=bool(args.get("hard_mode", False)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Information-Theory Word Puzzle Solver CLI")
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
