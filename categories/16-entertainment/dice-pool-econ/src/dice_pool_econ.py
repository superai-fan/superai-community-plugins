"""Pure-Python hypergeometric card-draw odds, multivariate combo solver, mulligan sim, and NdS dice-pool lab."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-dice-pool-econ"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "hypergeometric_draw",
        "description": "Compute exact hypergeometric probabilities P(X=k), P(X>=k), P(X<=k), EV, and variance for card draws.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck_size": {"type": "integer", "description": "Total cards in deck N."},
                "success_cards": {"type": "integer", "description": "Copies of target card K."},
                "draws": {"type": "integer", "description": "Cards drawn n."},
                "target_hits": {"type": "integer", "description": "Target hits k (default 1)."},
            },
            "required": ["deck_size", "success_cards", "draws"],
        },
    },
    {
        "name": "compute_combo_odds",
        "description": "Compute exact multivariate hypergeometric probability of drawing >= min_count from each named group.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck_size": {"type": "integer", "description": "Total deck size."},
                "draws": {"type": "integer", "description": "Cards drawn."},
                "requirements": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {name, copies, min_count}.",
                },
            },
            "required": ["deck_size", "draws", "requirements"],
        },
    },
    {
        "name": "simulate_mulligan",
        "description": "Run seeded Monte Carlo mulligan comparisons for keeping vs redrawing opening hands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck_size": {"type": "integer"},
                "resource_cards": {"type": "integer", "description": "Copies of key resource cards (e.g. mana/lands)."},
                "hand_size": {"type": "integer", "description": "Opening hand size (default 7)."},
                "min_resources": {"type": "integer", "description": "Minimum resources to keep."},
                "max_resources": {"type": "integer", "description": "Maximum resources to keep."},
                "london_mulligan": {"type": "boolean", "description": "Draw full hand and bottom 1 card on redraw."},
                "trials": {"type": "integer", "description": "Monte Carlo trials (default 4000)."},
                "seed": {"type": "integer", "description": "Deterministic seed (default 42)."},
            },
            "required": ["deck_size", "resource_cards", "min_resources", "max_resources"],
        },
    },
    {
        "name": "analyze_dice_pool",
        "description": "Compute exact probability distribution for NdS sum, keep_highest, keep_lowest, or success-count pools.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dice": {"type": "integer", "description": "Number of dice N (1..8)."},
                "sides": {"type": "integer", "description": "Sides per die S (2..20)."},
                "mode": {"type": "string", "enum": ["sum", "keep_highest", "keep_lowest", "count_successes"]},
                "target_number": {"type": "integer", "description": "Threshold for count_successes mode."},
            },
            "required": ["dice", "sides"],
        },
    },
]


def hypergeometric_draw(
    deck_size: int,
    success_cards: int,
    draws: int,
    target_hits: int = 1,
) -> dict[str, Any]:
    """Compute exact hypergeometric distribution for drawing cards without replacement."""
    n_pop = int(deck_size)
    k_succ = int(success_cards)
    n_draw = int(draws)
    k_hit = int(target_hits)
    if n_pop < 1:
        raise ValueError("deck_size must be >= 1.")
    if not (0 <= k_succ <= n_pop):
        raise ValueError("success_cards must be between 0 and deck_size.")
    if not (0 <= n_draw <= n_pop):
        raise ValueError("draws must be between 0 and deck_size.")
    if not (0 <= k_hit <= n_draw):
        raise ValueError("target_hits must be between 0 and draws.")

    denom = math.comb(n_pop, n_draw)
    low = max(0, n_draw - (n_pop - k_succ))
    high = min(k_succ, n_draw)
    pmf: list[dict[str, Any]] = []
    p_eq = 0.0
    p_ge = 0.0
    p_le = 0.0
    for x in range(low, high + 1):
        prob = (math.comb(k_succ, x) * math.comb(n_pop - k_succ, n_draw - x)) / denom
        pmf.append({"hits": x, "probability": round(prob, 6)})
        if x == k_hit:
            p_eq = prob
        if x >= k_hit:
            p_ge += prob
        if x <= k_hit:
            p_le += prob

    mean = n_draw * (k_succ / n_pop)
    var = 0.0
    if n_pop > 1:
        var = mean * (1.0 - k_succ / n_pop) * ((n_pop - n_draw) / (n_pop - 1))
    return {
        "deck_size": n_pop,
        "success_cards": k_succ,
        "draws": n_draw,
        "target_hits": k_hit,
        "p_exact": round(p_eq, 6),
        "p_at_least": round(p_ge, 6),
        "p_at_most": round(p_le, 6),
        "expected_hits": round(mean, 4),
        "std_dev": round(var ** 0.5, 4),
        "pmf": pmf,
    }


def compute_combo_odds(
    deck_size: int,
    draws: int,
    requirements: list[dict[str, Any]],
) -> dict[str, Any]:
    """Exact multivariate hypergeometric probability of hitting every group's min_count."""
    if not requirements:
        raise ValueError("requirements cannot be empty.")
    n_pop = int(deck_size)
    n_draw = int(draws)
    groups: list[tuple[str, int, int]] = []
    total_copies = 0
    total_min = 0
    for raw in requirements:
        name = str(raw.get("name", "group"))
        copies = int(raw["copies"])
        min_cnt = int(raw.get("min_count", 1))
        if copies < 0 or min_cnt < 0:
            raise ValueError("copies and min_count must be >= 0.")
        if min_cnt > copies:
            return {"deck_size": n_pop, "draws": n_draw, "p_combo": 0.0, "requirements": requirements}
        groups.append((name, copies, min_cnt))
        total_copies += copies
        total_min += min_cnt
    if total_copies > n_pop:
        raise ValueError("Sum of requirement copies exceeds deck_size.")
    if total_min > n_draw or n_draw > n_pop:
        return {"deck_size": n_pop, "draws": n_draw, "p_combo": 0.0, "requirements": requirements}

    other_cards = n_pop - total_copies
    denom = math.comb(n_pop, n_draw)
    valid_ways = 0

    def recurse(idx: int, remaining_draws: int, prod_ways: int) -> None:
        nonlocal valid_ways
        if idx == len(groups):
            if 0 <= remaining_draws <= other_cards:
                valid_ways += prod_ways * math.comb(other_cards, remaining_draws)
            return
        _, copies, min_cnt = groups[idx]
        max_take = min(copies, remaining_draws)
        rem_min = sum(g[2] for g in groups[idx + 1 :])
        for take in range(min_cnt, max_take + 1):
            if remaining_draws - take < rem_min:
                break
            recurse(idx + 1, remaining_draws - take, prod_ways * math.comb(copies, take))

    recurse(0, n_draw, 1)
    prob = valid_ways / denom if denom else 0.0
    return {
        "deck_size": n_pop,
        "draws": n_draw,
        "p_combo": round(prob, 6),
        "expected_attempts_for_combo": round(1.0 / prob, 2) if prob > 0 else None,
        "requirements": [{"name": n, "copies": c, "min_count": m} for n, c, m in groups],
    }


def simulate_mulligan(
    deck_size: int,
    resource_cards: int,
    min_resources: int,
    max_resources: int,
    hand_size: int = 7,
    london_mulligan: bool = True,
    trials: int = 4000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare keep-first-hand vs single mulligan opening consistency via seeded simulation."""
    if not (0 <= resource_cards <= deck_size):
        raise ValueError("resource_cards must be between 0 and deck_size.")
    if not (1 <= hand_size <= deck_size):
        raise ValueError("hand_size must be between 1 and deck_size.")
    if min_resources > max_resources:
        raise ValueError("min_resources cannot exceed max_resources.")
    if trials < 50 or trials > 50000:
        raise ValueError("trials must be between 50 and 50000.")

    deck = [1] * resource_cards + [0] * (deck_size - resource_cards)
    rng = random.Random(seed)
    natural_keeps = 0
    post_mull_keeps = 0

    for _ in range(trials):
        hand = rng.sample(deck, k=hand_size)
        res_cnt = sum(hand)
        if min_resources <= res_cnt <= max_resources:
            natural_keeps += 1
            post_mull_keeps += 1
            continue
        draw_n = hand_size if london_mulligan else max(1, hand_size - 1)
        mull = rng.sample(deck, k=draw_n)
        m_cnt = sum(mull)
        if london_mulligan and draw_n == hand_size:
            # Choose best drop if keeping brings hand closer to target band.
            if m_cnt > max_resources and m_cnt - 1 <= max_resources:
                m_cnt -= 1
            elif m_cnt < min_resources:
                pass
            elif min_resources <= m_cnt <= max_resources:
                pass
        if min_resources <= m_cnt <= max_resources:
            post_mull_keeps += 1

    nat_rate = natural_keeps / trials
    mull_rate = post_mull_keeps / trials
    return {
        "seed": seed,
        "trials": trials,
        "deck_size": deck_size,
        "resource_cards": resource_cards,
        "hand_size": hand_size,
        "keep_band": [min_resources, max_resources],
        "london_mulligan": london_mulligan,
        "natural_keep_rate": round(nat_rate, 4),
        "after_one_mulligan_rate": round(mull_rate, 4),
        "consistency_gain": round(mull_rate - nat_rate, 4),
    }


def analyze_dice_pool(
    dice: int,
    sides: int,
    mode: str = "sum",
    target_number: int | None = None,
) -> dict[str, Any]:
    """Compute exact probability distribution for NdS dice pools."""
    n = int(dice)
    s = int(sides)
    if n < 1 or n > 8:
        raise ValueError("dice must be between 1 and 8.")
    if s < 2 or s > 20:
        raise ValueError("sides must be between 2 and 20.")
    mode_key = mode.strip().lower()
    total_outcomes = s ** n

    dist: Counter[int] = Counter()
    if mode_key == "sum":
        dist = Counter({0: 1})
        for _ in range(n):
            nxt: Counter[int] = Counter()
            for val, cnt in dist.items():
                for face in range(1, s + 1):
                    nxt[val + face] += cnt
            dist = nxt
    elif mode_key == "keep_highest":
        for face in range(1, s + 1):
            dist[face] = (face ** n) - ((face - 1) ** n)
    elif mode_key == "keep_lowest":
        for face in range(1, s + 1):
            rem = s - face + 1
            dist[face] = (rem ** n) - ((rem - 1) ** n)
    elif mode_key == "count_successes":
        tn = int(target_number if target_number is not None else max(2, s - (s // 3)))
        if not (1 <= tn <= s):
            raise ValueError("target_number must be between 1 and sides.")
        p_hit = (s - tn + 1) / s
        mean = n * p_hit
        var = mean * (1.0 - p_hit)
        pmf_bin = []
        for k in range(n + 1):
            prob = math.comb(n, k) * (p_hit ** k) * ((1.0 - p_hit) ** (n - k))
            pmf_bin.append({"value": k, "probability": round(prob, 6)})
        return {
            "notation": f"{n}d{s} (>= {tn})",
            "mode": mode_key,
            "target_number": tn,
            "single_die_success_prob": round(p_hit, 4),
            "expected_value": round(mean, 4),
            "std_dev": round(var ** 0.5, 4),
            "distribution": pmf_bin,
        }
    else:
        raise ValueError(f"Unsupported mode {mode!r}.")

    mean = sum(val * cnt for val, cnt in dist.items()) / total_outcomes
    var = sum(((val - mean) ** 2) * cnt for val, cnt in dist.items()) / total_outcomes
    rows = [
        {"value": val, "ways": cnt, "probability": round(cnt / total_outcomes, 6)}
        for val, cnt in sorted(dist.items())
    ]
    return {
        "notation": f"{n}d{s}",
        "mode": mode_key,
        "total_outcomes": total_outcomes,
        "expected_value": round(mean, 4),
        "std_dev": round(var ** 0.5, 4),
        "min_value": min(dist.keys()),
        "max_value": max(dist.keys()),
        "distribution": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding probability lab function."""
    args = arguments or {}
    if name == "hypergeometric_draw":
        return hypergeometric_draw(
            deck_size=int(args["deck_size"]),
            success_cards=int(args["success_cards"]),
            draws=int(args["draws"]),
            target_hits=int(args.get("target_hits", 1)),
        )
    if name == "compute_combo_odds":
        return compute_combo_odds(
            deck_size=int(args["deck_size"]),
            draws=int(args["draws"]),
            requirements=list(args["requirements"]),
        )
    if name == "simulate_mulligan":
        return simulate_mulligan(
            deck_size=int(args["deck_size"]),
            resource_cards=int(args["resource_cards"]),
            min_resources=int(args["min_resources"]),
            max_resources=int(args["max_resources"]),
            hand_size=int(args.get("hand_size", 7)),
            london_mulligan=bool(args.get("london_mulligan", True)),
            trials=int(args.get("trials", 4000)),
            seed=int(args.get("seed", 42)),
        )
    if name == "analyze_dice_pool":
        return analyze_dice_pool(
            dice=int(args["dice"]),
            sides=int(args["sides"]),
            mode=str(args.get("mode", "sum")),
            target_number=args.get("target_number"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Boardgame Card-Deck & Probability Lab CLI")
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
