"""Pure Python 3.12 stdlib Nim, Misere Nim, Sprague-Grundy, and Wythoff impartial game lab."""

from __future__ import annotations

import argparse
import functools
import json
import math
from typing import Any

PLUGIN_ID = "superai-nim-game-theory"
PHI = (1.0 + math.sqrt(5.0)) / 2.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_nim",
        "description": "Compute nim-sum XOR, binary breakdown, P/N position status, and winning moves for normal or Misere Nim.",
        "inputSchema": {
            "type": "object",
            "required": ["heaps"],
            "properties": {
                "heaps": {"type": "array", "items": {"type": "integer"}},
                "misere": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "compute_subtraction_grundy",
        "description": "Compute Sprague-Grundy mex table for subtraction games and solve multi-heap positions.",
        "inputSchema": {
            "type": "object",
            "required": ["allowed_moves"],
            "properties": {
                "allowed_moves": {"type": "array", "items": {"type": "integer"}},
                "max_n": {"type": "integer", "minimum": 1, "maximum": 120, "default": 20},
                "heaps": {"type": "array", "items": {"type": "integer"}},
            },
        },
    },
    {
        "name": "analyze_wythoff_or_takeaway",
        "description": "Analyze a 2-heap Wythoff game position using golden-ratio Beatty cold pairs and suggest winning moves.",
        "inputSchema": {
            "type": "object",
            "required": ["heap_a", "heap_b"],
            "properties": {
                "heap_a": {"type": "integer", "minimum": 0, "maximum": 500},
                "heap_b": {"type": "integer", "minimum": 0, "maximum": 500},
            },
        },
    },
    {
        "name": "simulate_nim_match",
        "description": "Simulate a full normal or Misere Nim game with nim-sum trace and move rationales.",
        "inputSchema": {
            "type": "object",
            "required": ["heaps"],
            "properties": {
                "heaps": {"type": "array", "items": {"type": "integer"}},
                "misere": {"type": "boolean", "default": False},
                "p2_strategy": {"type": "string", "enum": ["optimal", "take_one"], "default": "take_one"},
            },
        },
    },
]


def _nim_sum(heaps: list[int]) -> int:
    return functools.reduce(lambda a, b: a ^ b, heaps, 0)


def _validate_heaps(heaps: list[int]) -> list[int]:
    if not isinstance(heaps, list) or not heaps:
        raise ValueError("heaps must be a non-empty list of non-negative integers.")
    cleaned = []
    for i, h in enumerate(heaps):
        if not isinstance(h, int) or isinstance(h, bool) or h < 0:
            raise ValueError(f"Heap {i} value {h!r} must be a non-negative integer.")
        cleaned.append(h)
    return cleaned


def _format_binary_table(heaps: list[int], xsum: int) -> list[dict[str, Any]]:
    width = max(max(heaps, default=0), xsum, 1).bit_length()
    return [
        {"heap_index": i, "size": h, "binary": format(h, f"0{width}b")}
        for i, h in enumerate(heaps)
    ]


def analyze_nim(heaps: list[int], misere: bool = False) -> dict[str, Any]:
    """Compute nim-sum XOR status and all optimal winning moves for normal or Misere Nim."""
    clean = _validate_heaps(heaps)
    nonzero = [h for h in clean if h > 0]
    if not nonzero:
        winner = "current_player" if misere else "previous_player"
        return {
            "heaps": clean,
            "misere": misere,
            "game_over": True,
            "position_type": "N-position" if misere else "P-position",
            "nim_sum": 0,
            "winning_moves": [],
            "explanation": f"All heaps are empty; {winner} wins.",
        }

    xsum = _nim_sum(clean)
    big_heaps = [i for i, h in enumerate(clean) if h > 1]
    winning_moves: list[dict[str, Any]] = []

    if misere and len(big_heaps) == 0:
        # Only size-1 heaps remain: win by leaving an odd number of size-1 heaps
        odd_count = (len(nonzero) % 2 == 1)
        is_winning = not odd_count
        if is_winning:
            idx = next(i for i, h in enumerate(clean) if h == 1)
            after = clean[:]
            after[idx] = 0
            winning_moves.append({
                "heap_index": idx,
                "remove": 1,
                "leave": 0,
                "resulting_heaps": after,
                "reason": "Leave an odd number of size-1 heaps in Misere endgame.",
            })
        explanation = (
            "Misere endgame (all heaps <= 1): even count wins by taking 1."
            if is_winning
            else "Misere endgame (all heaps <= 1): odd count is losing against optimal play."
        )
    elif misere and len(big_heaps) == 1:
        # Exactly one heap > 1: ALWAYS winning! Reduce it to 0 or 1 so odd # of 1s remain.
        idx = big_heaps[0]
        other_ones = sum(1 for i, h in enumerate(clean) if i != idx and h == 1)
        leave = 0 if (other_ones % 2 == 1) else 1
        after = clean[:]
        after[idx] = leave
        winning_moves.append({
            "heap_index": idx,
            "remove": clean[idx] - leave,
            "leave": leave,
            "resulting_heaps": after,
            "reason": f"Misere flip: reduce sole heap > 1 to {leave} to leave odd count of 1s.",
        })
        explanation = "Misere winning transition: exactly one heap exceeds 1."
    else:
        for i, h in enumerate(clean):
            target = h ^ xsum
            if target < h:
                after = clean[:]
                after[i] = target
                winning_moves.append({
                    "heap_index": i,
                    "remove": h - target,
                    "leave": target,
                    "resulting_heaps": after,
                    "reason": f"heap[{i}] ({h}) XOR nim_sum ({xsum}) = {target}, reducing nim_sum to 0.",
                })
        explanation = (
            f"nim_sum={xsum} > 0: N-position (first player wins with optimal move)."
            if xsum != 0
            else "nim_sum=0: P-position (second player wins against optimal play)."
        )

    is_n = len(winning_moves) > 0
    return {
        "heaps": clean,
        "misere": misere,
        "game_over": False,
        "nim_sum": xsum,
        "nim_sum_binary": format(xsum, f"0{max(max(clean), xsum, 1).bit_length()}b"),
        "position_type": "N-position" if is_n else "P-position",
        "current_player_wins": is_n,
        "winning_move_count": len(winning_moves),
        "winning_moves": winning_moves,
        "binary_table": _format_binary_table(clean, xsum),
        "explanation": explanation,
    }


def _mex(values: set[int]) -> int:
    k = 0
    while k in values:
        k += 1
    return k


def _detect_period(seq: list[int]) -> int | None:
    n = len(seq)
    for p in range(1, n // 2 + 1):
        if n - p >= p and seq[-p:] == seq[-2 * p : -p]:
            return p
    return None


def compute_subtraction_grundy(
    allowed_moves: list[int],
    max_n: int = 20,
    heaps: list[int] | None = None,
) -> dict[str, Any]:
    """Compute Sprague-Grundy numbers g(n) for a subtraction game and solve multi-heap state."""
    if not isinstance(allowed_moves, list) or not allowed_moves:
        raise ValueError("allowed_moves must be a non-empty list of positive integers.")
    moves = sorted({int(m) for m in allowed_moves if int(m) > 0})
    if not moves:
        raise ValueError("allowed_moves must contain positive integers.")
    limit = max(max_n, max(heaps) if heaps else 0)
    if limit > 200:
        raise ValueError("max_n / heap size exceeds limit of 200.")

    g = [0] * (limit + 1)
    for n in range(1, limit + 1):
        reachable = {g[n - m] for m in moves if n - m >= 0}
        g[n] = _mex(reachable)

    period = _detect_period(g)
    out: dict[str, Any] = {
        "allowed_moves": moves,
        "max_n": limit,
        "grundy_values": g[: max_n + 1],
        "losing_single_heaps": [n for n in range(max_n + 1) if g[n] == 0],
        "detected_period": period,
    }
    if heaps is not None:
        clean = _validate_heaps(heaps)
        g_heaps = [g[h] for h in clean]
        total_xor = _nim_sum(g_heaps)
        win_moves = []
        for i, h in enumerate(clean):
            for m in moves:
                if h - m >= 0 and (total_xor ^ g[h] ^ g[h - m]) == 0:
                    after = clean[:]
                    after[i] = h - m
                    win_moves.append({
                        "heap_index": i,
                        "remove": m,
                        "leave": h - m,
                        "resulting_heaps": after,
                    })
        out["multi_heap"] = {
            "heaps": clean,
            "heap_grundy": g_heaps,
            "xor_sum": total_xor,
            "position_type": "N-position" if total_xor != 0 else "P-position",
            "winning_moves": win_moves,
        }
    return out


def analyze_wythoff_or_takeaway(heap_a: int, heap_b: int) -> dict[str, Any]:
    """Evaluate a 2-heap Wythoff's game position (remove from one or equal from both)."""
    if heap_a < 0 or heap_b < 0:
        raise ValueError("Heap sizes must be non-negative integers.")
    a, b = min(heap_a, heap_b), max(heap_a, heap_b)
    diff = b - a
    cold_a = math.floor(diff * PHI)
    cold_b = cold_a + diff
    is_cold = (a == cold_a and b == cold_b)

    winning_moves: list[dict[str, Any]] = []
    if not is_cold:
        # 1. Remove equal amount from both heaps to match (cold_a, cold_b)
        if a > cold_a and b > cold_b:
            rem = a - cold_a
            winning_moves.append({
                "action": "remove_both",
                "remove": rem,
                "target": [cold_a, cold_b],
            })
        # 2. Check cold positions reachable by reducing one heap
        max_k = max(heap_a, heap_b) + 1
        for k in range(max_k):
            ck_a = math.floor(k * PHI)
            ck_b = ck_a + k
            if ck_a > max(heap_a, heap_b):
                break
            if ck_a == a and ck_b < b:
                winning_moves.append({"action": "reduce_larger", "remove": b - ck_b, "target": [ck_a, ck_b]})
            elif ck_b == a and ck_a < b:
                winning_moves.append({"action": "reduce_larger", "remove": b - ck_a, "target": [ck_a, ck_b]})
            elif ck_a == b and ck_b < a:
                winning_moves.append({"action": "reduce_smaller", "remove": a - ck_b, "target": [ck_a, ck_b]})
            elif ck_b == b and ck_a < a:
                winning_moves.append({"action": "reduce_smaller", "remove": a - ck_a, "target": [ck_a, ck_b]})

    return {
        "heaps": [heap_a, heap_b],
        "is_cold_position": is_cold,
        "position_type": "P-position" if is_cold else "N-position",
        "nearest_cold_pair_for_diff": [cold_a, cold_b],
        "winning_moves": winning_moves,
    }


def simulate_nim_match(
    heaps: list[int],
    misere: bool = False,
    p2_strategy: str = "take_one",
) -> dict[str, Any]:
    """Simulate a Nim match with turn-by-turn nim-sum diagnostics."""
    if p2_strategy not in {"optimal", "take_one"}:
        raise ValueError("p2_strategy must be 'optimal' or 'take_one'.")
    cur = _validate_heaps(heaps)
    player = 1
    history: list[dict[str, Any]] = []
    while any(h > 0 for h in cur):
        state = analyze_nim(cur, misere=misere)
        use_opt = (player == 1) or (p2_strategy == "optimal")
        if use_opt and state["winning_moves"]:
            mv = state["winning_moves"][0]
            h_idx, rem, reason = mv["heap_index"], mv["remove"], mv["reason"]
        else:
            h_idx = next(i for i, h in enumerate(cur) if h > 0)
            rem = 1
            reason = "Fallback: remove 1 from first non-empty heap."
        before = cur[:]
        cur[h_idx] -= rem
        history.append({
            "turn": len(history) + 1,
            "player": f"P{player}",
            "before": before,
            "nim_sum_before": state["nim_sum"],
            "heap_index": h_idx,
            "remove": rem,
            "after": cur[:],
            "reason": reason,
        })
        last_mover = player
        player = 2 if player == 1 else 1
    if not history:
        winner = "P1" if misere else "P2"
    else:
        winner = f"P{3 - last_mover}" if misere else f"P{last_mover}"
    return {
        "initial_heaps": _validate_heaps(heaps),
        "misere": misere,
        "p2_strategy": p2_strategy,
        "turns": len(history),
        "winner": winner,
        "history": history,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "analyze_nim":
        return analyze_nim(**args)
    if name == "compute_subtraction_grundy":
        return compute_subtraction_grundy(**args)
    if name == "analyze_wythoff_or_takeaway":
        return analyze_wythoff_or_takeaway(**args)
    if name == "simulate_nim_match":
        return simulate_nim_match(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Nim, Sprague-Grundy & Impartial Game Lab CLI")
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
