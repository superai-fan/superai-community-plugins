"""Deterministic consistent-hash prompt A/B router, SRM auditor, and UCB1/Thompson bandit simulator."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-ab-router"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_variant",
        "description": "Assign a sticky prompt variant deterministically via salted SHA-256 hash bucketing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string"},
                "variants": {"type": "array", "items": {"type": "object"}},
                "experiment_salt": {"type": "string", "default": "default_exp"},
            },
            "required": ["entity_id", "variants"],
        },
    },
    {
        "name": "audit_bucket_split",
        "description": "Bucket entity IDs across weighted variants and check for Sample Ratio Mismatch (SRM).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity_ids": {"type": "array", "items": {"type": "string"}},
                "variants": {"type": "array", "items": {"type": "object"}},
                "experiment_salt": {"type": "string", "default": "default_exp"},
            },
            "required": ["entity_ids", "variants"],
        },
    },
    {
        "name": "ucb1_select",
        "description": "Rank prompt variants using UCB1 exploration-exploitation upper confidence bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arms": {"type": "array", "items": {"type": "object"}, "description": "List of {id, pulls, total_reward}."},
                "exploration_c": {"type": "number", "default": 1.414},
            },
            "required": ["arms"],
        },
    },
    {
        "name": "simulate_bandit",
        "description": "Simulate offline multi-armed bandit allocation (ucb1 or thompson) over Bernoulli reward rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "true_rates": {"type": "object", "description": "Mapping of {variant_id: success_probability}."},
                "rounds": {"type": "integer", "default": 300},
                "strategy": {"type": "string", "enum": ["ucb1", "thompson"], "default": "thompson"},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["true_rates"],
        },
    },
]


def _normalize_variants(variants: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(variants, list) or not variants:
        raise ValueError("variants must be a non-empty list")
    norm = []
    for item in variants:
        vid = str(item["id"]).strip()
        w = max(0.0, float(item.get("weight", 1.0)))
        if not vid:
            raise ValueError("variant id must be non-empty")
        norm.append({"id": vid, "weight": w})
    if sum(v["weight"] for v in norm) <= 0:
        raise ValueError("total variant weight must be positive")
    return norm


def _bucket_for_entity(entity_id: str, salt: str) -> float:
    digest = hashlib.sha256(f"{salt}:{entity_id}".encode("utf-8")).digest()
    raw = int.from_bytes(digest[:8], "big")
    return raw / float(1 << 64)


def assign_variant(entity_id: str, variants: list[dict[str, Any]], experiment_salt: str = "default_exp") -> dict[str, Any]:
    """Assign a deterministic variant using consistent hash bucketing."""
    if not isinstance(entity_id, str) or not entity_id:
        raise ValueError("entity_id must be a non-empty string")
    norm = _normalize_variants(variants)
    total_w = sum(v["weight"] for v in norm)
    bucket = _bucket_for_entity(entity_id, experiment_salt)
    cursor = 0.0
    chosen = norm[-1]["id"]
    for v in norm:
        cursor += v["weight"] / total_w
        if bucket < cursor:
            chosen = v["id"]
            break
    return {
        "plugin_id": PLUGIN_ID,
        "entity_id": entity_id,
        "experiment_salt": experiment_salt,
        "bucket": round(bucket, 6),
        "assigned_variant": chosen,
    }


def audit_bucket_split(entity_ids: list[str], variants: list[dict[str, Any]], experiment_salt: str = "default_exp") -> dict[str, Any]:
    """Evaluate observed vs expected bucket proportions for SRM risk."""
    if not isinstance(entity_ids, list) or not entity_ids:
        raise ValueError("entity_ids must be a non-empty list")
    norm = _normalize_variants(variants)
    total_w = sum(v["weight"] for v in norm)
    counts: Counter[str] = Counter()
    for eid in entity_ids:
        counts[assign_variant(str(eid), norm, experiment_salt)["assigned_variant"]] += 1

    n = len(entity_ids)
    chi2 = 0.0
    breakdown = []
    for v in norm:
        exp_ratio = v["weight"] / total_w
        exp_cnt = n * exp_ratio
        obs_cnt = counts[v["id"]]
        if exp_cnt > 0:
            chi2 += ((obs_cnt - exp_cnt) ** 2) / exp_cnt
        breakdown.append(
            {
                "id": v["id"],
                "expected_ratio": round(exp_ratio, 4),
                "observed_ratio": round(obs_cnt / n, 4),
                "expected_count": round(exp_cnt, 2),
                "observed_count": obs_cnt,
            }
        )

    df = max(1, len(norm) - 1)
    # Conservative threshold approximation for alpha ~= 0.01.
    srm_threshold = {1: 6.63, 2: 9.21, 3: 11.34}.get(df, 6.63 + 2.5 * df)
    return {
        "plugin_id": PLUGIN_ID,
        "sample_size": n,
        "chi2_stat": round(chi2, 4),
        "srm_threshold": srm_threshold,
        "srm_detected": chi2 > srm_threshold,
        "breakdown": breakdown,
    }


def ucb1_select(arms: list[dict[str, Any]], exploration_c: float = 1.414) -> dict[str, Any]:
    """Select the next prompt variant using UCB1 upper confidence bounds."""
    if not isinstance(arms, list) or not arms:
        raise ValueError("arms must be a non-empty list")
    total_pulls = sum(max(0, int(a.get("pulls", 0))) for a in arms)
    scored = []
    for a in arms:
        aid = str(a["id"])
        pulls = max(0, int(a.get("pulls", 0)))
        reward = float(a.get("total_reward", 0.0))
        if pulls == 0:
            scored.append({"id": aid, "pulls": 0, "mean_reward": 0.0, "bonus": float("inf"), "ucb_score": 999999.0})
        else:
            mean_r = reward / pulls
            bonus = exploration_c * math.sqrt(math.log(max(2, total_pulls)) / pulls)
            scored.append({"id": aid, "pulls": pulls, "mean_reward": round(mean_r, 4), "bonus": round(bonus, 4), "ucb_score": round(mean_r + bonus, 4)})
    scored.sort(key=lambda r: (-r["ucb_score"], r["id"]))
    return {"plugin_id": PLUGIN_ID, "total_pulls": total_pulls, "selected_arm": scored[0]["id"], "ranking": scored}


def simulate_bandit(
    true_rates: dict[str, float],
    rounds: int = 300,
    strategy: str = "thompson",
    seed: int = 42,
) -> dict[str, Any]:
    """Run a seeded offline multi-armed bandit simulation."""
    if not isinstance(true_rates, dict) or len(true_rates) < 2:
        raise ValueError("true_rates must contain at least 2 variants")
    if strategy not in {"ucb1", "thompson"}:
        raise ValueError("strategy must be 'ucb1' or 'thompson'")
    if rounds < 1:
        raise ValueError("rounds must be positive")

    rng = random.Random(seed)
    arm_ids = sorted(str(k) for k in true_rates.keys())
    rates = {aid: max(0.0, min(1.0, float(true_rates[aid]))) for aid in arm_ids}
    best_rate = max(rates.values())

    pulls = {aid: 0 for aid in arm_ids}
    wins = {aid: 0 for aid in arm_ids}
    total_reward = 0
    regret = 0.0

    for t in range(1, rounds + 1):
        if strategy == "ucb1":
            unpulled = [aid for aid in arm_ids if pulls[aid] == 0]
            if unpulled:
                chosen = unpulled[0]
            else:
                chosen = max(
                    arm_ids,
                    key=lambda aid: (wins[aid] / pulls[aid]) + math.sqrt(2.0 * math.log(t) / pulls[aid]),
                )
        else:
            chosen = max(arm_ids, key=lambda aid: rng.betavariate(wins[aid] + 1, (pulls[aid] - wins[aid]) + 1))

        reward = 1 if rng.random() < rates[chosen] else 0
        pulls[chosen] += 1
        wins[chosen] += reward
        total_reward += reward
        regret += best_rate - rates[chosen]

    most_pulled = max(arm_ids, key=lambda aid: pulls[aid])
    return {
        "plugin_id": PLUGIN_ID,
        "strategy": strategy,
        "rounds": rounds,
        "total_reward": total_reward,
        "cumulative_regret": round(regret, 4),
        "most_pulled_variant": most_pulled,
        "best_true_variant": max(arm_ids, key=lambda aid: rates[aid]),
        "arms": [
            {"id": aid, "pulls": pulls[aid], "wins": wins[aid], "est_rate": round(wins[aid] / pulls[aid], 4) if pulls[aid] else 0.0, "true_rate": rates[aid]}
            for aid in arm_ids
        ],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "assign_variant":
        return assign_variant(entity_id=args["entity_id"], variants=args["variants"], experiment_salt=str(args.get("experiment_salt", "default_exp")))
    if name == "audit_bucket_split":
        return audit_bucket_split(entity_ids=args["entity_ids"], variants=args["variants"], experiment_salt=str(args.get("experiment_salt", "default_exp")))
    if name == "ucb1_select":
        return ucb1_select(arms=args["arms"], exploration_c=float(args.get("exploration_c", 1.414)))
    if name == "simulate_bandit":
        return simulate_bandit(
            true_rates=args["true_rates"],
            rounds=int(args.get("rounds", 300)),
            strategy=str(args.get("strategy", "thompson")),
            seed=int(args.get("seed", 42)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Deterministic Traffic Split & Bandit Router CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
