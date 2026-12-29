"""Pure-Python RPG drop-table validator, exact soft/hard pity calculator, Monte Carlo simulator, and shard economy modeler."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-rpg-loot-balancer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_drop_table",
        "description": "Validate weighted RPG loot entries, normalize drop rates, compute rarity shares and expected value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {name, rarity, weight, value?}.",
                },
            },
            "required": ["entries"],
        },
    },
    {
        "name": "compute_pity_curve",
        "description": "Compute exact PMF/CDF, expected pulls, median, p90/p99, and effective rate for a soft/hard pity curve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_rate": {"type": "number", "description": "Base drop probability per pull in (0, 1]."},
                "soft_pity_start": {"type": "integer", "description": "Pull index (1-based) where soft pity boost starts."},
                "soft_pity_step": {"type": "number", "description": "Additive probability boost per pull from soft pity."},
                "hard_pity": {"type": "integer", "description": "Guaranteed pull index (hard pity cap)."},
            },
            "required": ["base_rate", "hard_pity"],
        },
    },
    {
        "name": "simulate_pity_pulls",
        "description": "Run a deterministic seeded Monte Carlo simulation of pity pull trials.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_rate": {"type": "number"},
                "hard_pity": {"type": "integer"},
                "soft_pity_start": {"type": "integer"},
                "soft_pity_step": {"type": "number"},
                "trials": {"type": "integer", "description": "Number of simulated drops (default 2000)."},
                "seed": {"type": "integer", "description": "Random seed (default 42)."},
            },
            "required": ["base_rate", "hard_pity"],
        },
    },
    {
        "name": "model_shard_economy",
        "description": "Model duplicate-drop shard conversion, guaranteed crafting cost, and effective value per pull.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}, "description": "Loot entries with optional shards field."},
                "craft_cost_shards": {"type": "number", "description": "Shards required to craft a target reward."},
                "pull_cost_currency": {"type": "number", "description": "In-game currency cost per pull (default 100)."},
            },
            "required": ["entries", "craft_cost_shards"],
        },
    },
]


def _percentile_from_sorted(values: list[int], pct: float) -> int:
    if not values:
        return 0
    idx = min(len(values) - 1, max(0, int(round((len(values) - 1) * pct))))
    return values[idx]


def _pull_rate(pull: int, base_rate: float, soft_pity_start: int | None, soft_pity_step: float, hard_pity: int) -> float:
    if pull >= hard_pity:
        return 1.0
    if soft_pity_start is not None and pull >= soft_pity_start and soft_pity_step > 0:
        boost = (pull - soft_pity_start + 1) * soft_pity_step
        return min(1.0, base_rate + boost)
    return base_rate


def analyze_drop_table(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate weighted loot entries and calculate probabilities, rarity breakdown, and EV."""
    if not entries:
        raise ValueError("entries list cannot be empty.")
    total_weight = 0.0
    normalized: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    warnings: list[str] = []

    for idx, raw in enumerate(entries):
        name = str(raw.get("name", f"item_{idx + 1}")).strip()
        rarity = str(raw.get("rarity", "common")).strip().lower()
        weight = float(raw["weight"])
        value = float(raw.get("value", 0.0))
        if weight < 0:
            raise ValueError(f"Item '{name}' weight must be >= 0, got {weight}.")
        if weight == 0:
            warnings.append(f"Item '{name}' has zero weight and will never drop.")
        if name in seen_names:
            warnings.append(f"Duplicate item name '{name}' detected.")
        seen_names.add(name)
        total_weight += weight
        normalized.append({"name": name, "rarity": rarity, "weight": weight, "value": value})

    if total_weight <= 0:
        raise ValueError("Total drop-table weight must be > 0.")

    rarity_shares: Counter[str] = Counter()
    ev = 0.0
    ev_sq = 0.0
    for item in normalized:
        prob = item["weight"] / total_weight
        item["probability"] = round(prob, 6)
        item["expected_contribution"] = round(prob * item["value"], 4)
        rarity_shares[item["rarity"]] += prob
        ev += prob * item["value"]
        ev_sq += prob * (item["value"] ** 2)

    variance = max(0.0, ev_sq - ev * ev)
    return {
        "item_count": len(normalized),
        "total_weight": round(total_weight, 4),
        "expected_value": round(ev, 4),
        "value_std_dev": round(variance ** 0.5, 4),
        "rarity_distribution": {k: round(v, 6) for k, v in sorted(rarity_shares.items())},
        "items": normalized,
        "warnings": warnings,
    }


def compute_pity_curve(
    base_rate: float,
    hard_pity: int,
    soft_pity_start: int | None = None,
    soft_pity_step: float = 0.0,
) -> dict[str, Any]:
    """Compute exact PMF, CDF, expected pulls, percentiles, and effective rate with soft/hard pity."""
    if not (0.0 < base_rate <= 1.0):
        raise ValueError("base_rate must be in (0, 1].")
    if hard_pity < 1 or hard_pity > 1000:
        raise ValueError("hard_pity must be between 1 and 1000.")
    if soft_pity_start is not None and not (1 <= soft_pity_start <= hard_pity):
        raise ValueError("soft_pity_start must be between 1 and hard_pity.")
    if soft_pity_step < 0.0 or soft_pity_step > 1.0:
        raise ValueError("soft_pity_step must be in [0, 1].")

    survival = 1.0
    cdf = 0.0
    expected_pulls = 0.0
    pmf_rows: list[dict[str, Any]] = []
    p50 = p90 = p99 = None

    for pull in range(1, hard_pity + 1):
        rate = _pull_rate(pull, base_rate, soft_pity_start, soft_pity_step, hard_pity)
        prob_hit = survival * rate
        survival *= (1.0 - rate)
        cdf += prob_hit
        expected_pulls += pull * prob_hit
        if p50 is None and cdf >= 0.50:
            p50 = pull
        if p90 is None and cdf >= 0.90:
            p90 = pull
        if p99 is None and cdf >= 0.99:
            p99 = pull
        pmf_rows.append(
            {
                "pull": pull,
                "instant_rate": round(rate, 5),
                "pmf": round(prob_hit, 6),
                "cdf": round(min(1.0, cdf), 6),
            }
        )

    effective_rate = 1.0 / expected_pulls if expected_pulls > 0 else 1.0
    return {
        "base_rate": base_rate,
        "soft_pity_start": soft_pity_start,
        "soft_pity_step": soft_pity_step,
        "hard_pity": hard_pity,
        "expected_pulls": round(expected_pulls, 3),
        "raw_expected_pulls": round(1.0 / base_rate, 3),
        "effective_rate": round(effective_rate, 6),
        "rate_lift_factor": round(effective_rate / base_rate, 3),
        "median_pull": p50 or hard_pity,
        "p90_pull": p90 or hard_pity,
        "p99_pull": p99 or hard_pity,
        "curve": pmf_rows,
    }


def simulate_pity_pulls(
    base_rate: float,
    hard_pity: int,
    soft_pity_start: int | None = None,
    soft_pity_step: float = 0.0,
    trials: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Run deterministic Monte Carlo trials and compare against exact theoretical expectations."""
    if trials < 10 or trials > 50000:
        raise ValueError("trials must be between 10 and 50000.")
    theory = compute_pity_curve(base_rate, hard_pity, soft_pity_start=soft_pity_start, soft_pity_step=soft_pity_step)
    rng = random.Random(seed)
    pull_counts: list[int] = []
    hit_hard_pity = 0
    for _ in range(trials):
        for pull in range(1, hard_pity + 1):
            rate = _pull_rate(pull, base_rate, soft_pity_start, soft_pity_step, hard_pity)
            if rng.random() < rate:
                pull_counts.append(pull)
                if pull == hard_pity:
                    hit_hard_pity += 1
                break
    pull_counts.sort()
    emp_mean = sum(pull_counts) / len(pull_counts)
    return {
        "seed": seed,
        "trials": trials,
        "empirical_mean_pulls": round(emp_mean, 3),
        "theoretical_expected_pulls": theory["expected_pulls"],
        "mean_delta": round(emp_mean - theory["expected_pulls"], 3),
        "empirical_median": _percentile_from_sorted(pull_counts, 0.50),
        "empirical_p90": _percentile_from_sorted(pull_counts, 0.90),
        "empirical_p99": _percentile_from_sorted(pull_counts, 0.99),
        "hard_pity_hit_rate": round(hit_hard_pity / trials, 4),
    }


def model_shard_economy(
    entries: list[dict[str, Any]],
    craft_cost_shards: float,
    pull_cost_currency: float = 100.0,
) -> dict[str, Any]:
    """Calculate expected shards per pull, worst-case spark pulls, and currency ROI."""
    if craft_cost_shards <= 0:
        raise ValueError("craft_cost_shards must be > 0.")
    if pull_cost_currency <= 0:
        raise ValueError("pull_cost_currency must be > 0.")
    table = analyze_drop_table(entries)
    total_weight = sum(float(e["weight"]) for e in entries)
    expected_shards = 0.0
    for raw in entries:
        prob = float(raw["weight"]) / total_weight
        shards = float(raw.get("shards", 0.0))
        expected_shards += prob * shards
    pulls_to_craft = (craft_cost_shards / expected_shards) if expected_shards > 0 else None
    currency_to_craft = (pulls_to_craft * pull_cost_currency) if pulls_to_craft is not None else None
    return {
        "expected_value_per_pull": table["expected_value"],
        "expected_shards_per_pull": round(expected_shards, 4),
        "craft_cost_shards": craft_cost_shards,
        "pull_cost_currency": pull_cost_currency,
        "avg_pulls_to_craft": round(pulls_to_craft, 2) if pulls_to_craft is not None else None,
        "avg_currency_to_craft": round(currency_to_craft, 2) if currency_to_craft is not None else None,
        "value_per_100_currency": round((table["expected_value"] / pull_cost_currency) * 100.0, 4),
        "rarity_distribution": table["rarity_distribution"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding RPG loot balancer function."""
    args = arguments or {}
    if name == "analyze_drop_table":
        return analyze_drop_table(entries=list(args["entries"]))
    if name == "compute_pity_curve":
        return compute_pity_curve(
            base_rate=float(args["base_rate"]),
            hard_pity=int(args["hard_pity"]),
            soft_pity_start=args.get("soft_pity_start"),
            soft_pity_step=float(args.get("soft_pity_step", 0.0)),
        )
    if name == "simulate_pity_pulls":
        return simulate_pity_pulls(
            base_rate=float(args["base_rate"]),
            hard_pity=int(args["hard_pity"]),
            soft_pity_start=args.get("soft_pity_start"),
            soft_pity_step=float(args.get("soft_pity_step", 0.0)),
            trials=int(args.get("trials", 2000)),
            seed=int(args.get("seed", 42)),
        )
    if name == "model_shard_economy":
        return model_shard_economy(
            entries=list(args["entries"]),
            craft_cost_shards=float(args["craft_cost_shards"]),
            pull_cost_currency=float(args.get("pull_cost_currency", 100.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RPG Drop-Table, Pity & Economy Balancer CLI")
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
