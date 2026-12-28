"""Pure Python 3.12 stdlib Mastermind referee, candidate filter, and minimax/entropy solver."""

from __future__ import annotations

import argparse
import itertools
import json
import math
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-mastermind-solver"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_guess",
        "description": "Evaluate exact (black) and misplaced (white) peg feedback for a Mastermind guess against a secret code.",
        "inputSchema": {
            "type": "object",
            "required": ["secret", "guess"],
            "properties": {
                "secret": {"type": "array", "items": {"type": "integer"}},
                "guess": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
    {
        "name": "filter_candidates",
        "description": "Filter consistent secret candidates from a history of {guess, blacks, whites} clues.",
        "inputSchema": {
            "type": "object",
            "required": ["history"],
            "properties": {
                "history": {"type": "array", "items": {"type": "object"}},
                "code_length": {"type": "integer", "minimum": 2, "maximum": 5, "default": 4},
                "colors": {"type": "integer", "minimum": 2, "maximum": 8, "default": 6},
                "allow_duplicates": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "suggest_next_guess",
        "description": "Recommend an optimal next guess using Knuth minimax or Shannon entropy.",
        "inputSchema": {
            "type": "object",
            "required": ["history"],
            "properties": {
                "history": {"type": "array", "items": {"type": "object"}},
                "code_length": {"type": "integer", "minimum": 2, "maximum": 5, "default": 4},
                "colors": {"type": "integer", "minimum": 2, "maximum": 8, "default": 6},
                "allow_duplicates": {"type": "boolean", "default": True},
                "strategy": {"type": "string", "enum": ["minimax", "entropy"], "default": "minimax"},
            },
        },
    },
    {
        "name": "simulate_game",
        "description": "Run a complete automated Mastermind solving game against a secret code with full turn trace.",
        "inputSchema": {
            "type": "object",
            "required": ["secret"],
            "properties": {
                "secret": {"type": "array", "items": {"type": "integer"}},
                "colors": {"type": "integer", "minimum": 2, "maximum": 8, "default": 6},
                "allow_duplicates": {"type": "boolean", "default": True},
                "strategy": {"type": "string", "enum": ["minimax", "entropy"], "default": "minimax"},
                "max_turns": {"type": "integer", "minimum": 1, "maximum": 15, "default": 10},
            },
        },
    },
]


def _feedback(secret: tuple[int, ...], guess: tuple[int, ...]) -> tuple[int, int]:
    blacks = sum(1 for a, b in zip(secret, guess) if a == b)
    if blacks == len(secret):
        return blacks, 0
    s_counts: dict[int, int] = {}
    g_counts: dict[int, int] = {}
    for a, b in zip(secret, guess):
        if a != b:
            s_counts[a] = s_counts.get(a, 0) + 1
            g_counts[b] = g_counts.get(b, 0) + 1
    whites = sum(min(cnt, g_counts.get(col, 0)) for col, cnt in s_counts.items())
    return blacks, whites


def _validate_params(code_length: int, colors: int, allow_duplicates: bool) -> None:
    if not (2 <= code_length <= 5):
        raise ValueError("code_length must be between 2 and 5.")
    if not (2 <= colors <= 8):
        raise ValueError("colors must be between 2 and 8.")
    if not allow_duplicates and code_length > colors:
        raise ValueError("colors must be >= code_length when allow_duplicates is False.")


def _generate_universe(code_length: int, colors: int, allow_duplicates: bool) -> list[tuple[int, ...]]:
    _validate_params(code_length, colors, allow_duplicates)
    size = (colors ** code_length) if allow_duplicates else math.perm(colors, code_length)
    if size > 4096:
        raise ValueError(f"Search space too large ({size}); reduce code_length or colors.")
    if allow_duplicates:
        return list(itertools.product(range(colors), repeat=code_length))
    return list(itertools.permutations(range(colors), code_length))


def score_guess(secret: list[int], guess: list[int]) -> dict[str, Any]:
    """Compute exact (black) and color-only (white) pegs for a guess."""
    if not isinstance(secret, list) or not isinstance(guess, list) or not secret:
        raise ValueError("secret and guess must be non-empty lists of integers.")
    if len(secret) != len(guess):
        raise ValueError("secret and guess must have equal length.")
    blacks, whites = _feedback(tuple(int(x) for x in secret), tuple(int(x) for x in guess))
    return {
        "secret_length": len(secret),
        "guess": guess,
        "blacks": blacks,
        "whites": whites,
        "solved": blacks == len(secret),
    }


def _apply_history(
    universe: list[tuple[int, ...]],
    history: list[dict[str, Any]],
    code_length: int,
) -> list[tuple[int, ...]]:
    candidates = universe
    for idx, turn in enumerate(history):
        if "guess" not in turn or "blacks" not in turn or "whites" not in turn:
            raise ValueError(f"History entry {idx} requires 'guess', 'blacks', and 'whites'.")
        g = tuple(int(x) for x in turn["guess"])
        if len(g) != code_length:
            raise ValueError(f"History entry {idx} guess length {len(g)} != {code_length}.")
        target = (int(turn["blacks"]), int(turn["whites"]))
        candidates = [c for c in candidates if _feedback(c, g) == target]
    return candidates


def filter_candidates(
    history: list[dict[str, Any]],
    code_length: int = 4,
    colors: int = 6,
    allow_duplicates: bool = True,
) -> dict[str, Any]:
    """Filter remaining valid Mastermind secret codes given feedback history."""
    universe = _generate_universe(code_length, colors, allow_duplicates)
    candidates = _apply_history(universe, history, code_length)
    return {
        "code_length": code_length,
        "colors": colors,
        "universe_size": len(universe),
        "remaining_count": len(candidates),
        "consistent": len(candidates) > 0,
        "solved": len(candidates) == 1,
        "sample_candidates": [list(c) for c in candidates[:12]],
    }


def _opening_guess(code_length: int, colors: int, allow_duplicates: bool) -> tuple[int, ...]:
    if code_length == 4 and colors >= 2 and allow_duplicates:
        return (0, 0, 1, 1)
    if allow_duplicates:
        half = code_length // 2
        return tuple(0 if i < half else (1 % colors) for i in range(code_length))
    return tuple(range(code_length))


def _partition_metrics(guess: tuple[int, ...], candidates: list[tuple[int, ...]]) -> tuple[int, float, float]:
    buckets: Counter[tuple[int, int]] = Counter()
    for c in candidates:
        buckets[_feedback(c, guess)] += 1
    total = len(candidates)
    worst_case = max(buckets.values())
    entropy = -sum((cnt / total) * math.log2(cnt / total) for cnt in buckets.values())
    expected_rem = sum((cnt * cnt) / total for cnt in buckets.values())
    return worst_case, entropy, expected_rem


def _choose_guess(
    universe: list[tuple[int, ...]],
    candidates: list[tuple[int, ...]],
    strategy: str,
    code_length: int,
    colors: int,
    allow_duplicates: bool,
) -> tuple[tuple[int, ...], dict[str, Any]]:
    if len(candidates) == 1:
        return candidates[0], {"worst_case_remaining": 1, "entropy_bits": 0.0, "expected_remaining": 1.0}
    if len(candidates) == len(universe):
        opener = _opening_guess(code_length, colors, allow_duplicates)
        wc, ent, exp = _partition_metrics(opener, candidates)
        return opener, {"worst_case_remaining": wc, "entropy_bits": round(ent, 4), "expected_remaining": round(exp, 2)}

    cand_set = set(candidates)
    # Full Knuth pool when manageable; candidate-focused pool when large for fast response
    if len(candidates) <= 120 and len(universe) <= 1296:
        guess_pool = universe
    else:
        guess_pool = candidates[:250]

    best_guess = candidates[0]
    best_key: tuple[float, ...] = (1e9, 1e9, 1e9)
    best_metrics = (len(candidates), 0.0, float(len(candidates)))

    for g in guess_pool:
        wc, ent, exp = _partition_metrics(g, candidates)
        is_cand_pen = 0.0 if g in cand_set else 1.0
        if strategy == "minimax":
            key = (float(wc), is_cand_pen, -ent)
        else:
            key = (-ent, is_cand_pen, float(wc))
        if key < best_key:
            best_key = key
            best_guess = g
            best_metrics = (wc, ent, exp)
    return best_guess, {
        "worst_case_remaining": best_metrics[0],
        "entropy_bits": round(best_metrics[1], 4),
        "expected_remaining": round(best_metrics[2], 2),
        "guess_in_candidates": best_guess in cand_set,
    }


def suggest_next_guess(
    history: list[dict[str, Any]],
    code_length: int = 4,
    colors: int = 6,
    allow_duplicates: bool = True,
    strategy: str = "minimax",
) -> dict[str, Any]:
    """Compute the optimal next Mastermind guess minimizing worst-case or maximizing entropy."""
    if strategy not in {"minimax", "entropy"}:
        raise ValueError("strategy must be 'minimax' or 'entropy'.")
    universe = _generate_universe(code_length, colors, allow_duplicates)
    candidates = _apply_history(universe, history, code_length)
    if not candidates:
        return {
            "consistent": False,
            "remaining_count": 0,
            "suggested_guess": None,
            "error": "Feedback history is contradictory; no valid secret matches.",
        }
    guess, metrics = _choose_guess(universe, candidates, strategy, code_length, colors, allow_duplicates)
    return {
        "consistent": True,
        "strategy": strategy,
        "remaining_count": len(candidates),
        "suggested_guess": list(guess),
        **metrics,
    }


def simulate_game(
    secret: list[int],
    colors: int = 6,
    allow_duplicates: bool = True,
    strategy: str = "minimax",
    max_turns: int = 10,
) -> dict[str, Any]:
    """Automatically solve a Mastermind secret code and return full turn-by-turn trace."""
    if not isinstance(secret, list) or not secret:
        raise ValueError("secret must be a non-empty list of integers.")
    code_length = len(secret)
    if any(not (0 <= int(x) < colors) for x in secret):
        raise ValueError(f"All secret digits must be in 0..{colors - 1}.")
    if not allow_duplicates and len(set(secret)) != len(secret):
        raise ValueError("Secret contains duplicate digits while allow_duplicates is False.")
    if strategy not in {"minimax", "entropy"}:
        raise ValueError("strategy must be 'minimax' or 'entropy'.")

    secret_tup = tuple(int(x) for x in secret)
    universe = _generate_universe(code_length, colors, allow_duplicates)
    candidates = list(universe)
    trace: list[dict[str, Any]] = []
    solved = False

    for turn in range(1, max_turns + 1):
        guess, metrics = _choose_guess(universe, candidates, strategy, code_length, colors, allow_duplicates)
        blacks, whites = _feedback(secret_tup, guess)
        before_cnt = len(candidates)
        candidates = [c for c in candidates if _feedback(c, guess) == (blacks, whites)]
        trace.append({
            "turn": turn,
            "guess": list(guess),
            "blacks": blacks,
            "whites": whites,
            "candidates_before": before_cnt,
            "candidates_after": len(candidates),
            "entropy_bits": metrics["entropy_bits"],
        })
        if blacks == code_length:
            solved = True
            break

    return {
        "secret": list(secret_tup),
        "strategy": strategy,
        "solved": solved,
        "turns_used": len(trace),
        "trace": trace,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "score_guess":
        return score_guess(**args)
    if name == "filter_candidates":
        return filter_candidates(**args)
    if name == "suggest_next_guess":
        return suggest_next_guess(**args)
    if name == "simulate_game":
        return simulate_game(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Mastermind Codebreaker & Knuth Minimax CLI")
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
