"""Tiered Working/Short/Long Memory lifecycle planner using recency, salience, and token budgets."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-agent-memory-ttl"

VALID_TIERS = ("working", "episodic", "semantic")

DEFAULT_POLICY: dict[str, dict[str, float]] = {
    "working": {
        "ttl_hours": 4.0,
        "half_life_hours": 2.0,
        "promote_score": 0.68,
        "promote_min_access": 2.0,
        "demote_score": 0.30,
        "evict_score": 0.16,
    },
    "episodic": {
        "ttl_hours": 168.0,
        "half_life_hours": 48.0,
        "promote_score": 0.74,
        "promote_min_access": 3.0,
        "demote_score": 0.28,
        "evict_score": 0.14,
    },
    "semantic": {
        "ttl_hours": 4320.0,
        "half_life_hours": 720.0,
        "promote_score": 2.0,
        "promote_min_access": 999.0,
        "demote_score": 0.25,
        "evict_score": 0.10,
    },
}

DEFAULT_BUDGETS: dict[str, int] = {
    "working": 2000,
    "episodic": 8000,
    "semantic": 16000,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_memory_entries",
        "description": "Compute recency decay, frequency boost, and composite retention score for memory entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "weights": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "plan_tier_transitions",
        "description": "Assign keep, promote, demote, or evict actions for entries across working, episodic, and semantic tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "weights": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "enforce_tier_budgets",
        "description": "Enforce per-tier token budgets with demotion spill from working to episodic and eviction for overflow.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "budgets": {"type": "object"},
                "policy": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "simulate_ttl_horizon",
        "description": "Simulate memory entry survival counts and token usage at future elapsed-hour checkpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "horizons_hours": {"type": "array", "items": {"type": "number"}},
                "policy": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
]


def _merge_policy(custom: dict[str, Any] | None) -> dict[str, dict[str, float]]:
    merged = {tier: dict(cfg) for tier, cfg in DEFAULT_POLICY.items()}
    if not custom:
        return merged
    for tier, override in custom.items():
        if tier in merged and isinstance(override, dict):
            for key, val in override.items():
                if key in merged[tier]:
                    merged[tier][key] = float(val)
    return merged


def _normalize_weights(custom: dict[str, Any] | None) -> dict[str, float]:
    raw = {
        "recency": 0.40,
        "salience": 0.40,
        "frequency": 0.20,
    }
    if isinstance(custom, dict):
        for k in raw:
            if k in custom:
                raw[k] = max(0.0, float(custom[k]))
    total = sum(raw.values())
    if total <= 0.0:
        raise ValueError("weights must sum to a positive number")
    return {k: v / total for k, v in raw.items()}


def _normalize_entry(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"entry at index {idx} must be an object")
    tier = str(raw.get("tier", "working")).lower()
    if tier not in VALID_TIERS:
        raise ValueError(f"Invalid tier '{tier}'; expected one of {VALID_TIERS}")
    tokens = max(0, int(raw.get("tokens", 64)))
    age_hours = max(0.0, float(raw.get("age_hours", 0.0)))
    salience = min(1.0, max(0.0, float(raw.get("salience", 0.5))))
    access_count = max(0, int(raw.get("access_count", 1)))
    pinned = bool(raw.get("pinned", False))
    ttl_override = raw.get("ttl_hours")
    return {
        "id": str(raw.get("id", f"mem-{idx + 1}")),
        "tier": tier,
        "tokens": tokens,
        "age_hours": age_hours,
        "salience": salience,
        "access_count": access_count,
        "pinned": pinned,
        "ttl_hours": float(ttl_override) if ttl_override is not None else None,
        "tag": str(raw.get("tag", "general")),
    }


def _score_single(
    item: dict[str, Any],
    policy: dict[str, dict[str, float]],
    weights: dict[str, float],
    extra_hours: float = 0.0,
) -> dict[str, Any]:
    cfg = policy[item["tier"]]
    age = item["age_hours"] + max(0.0, extra_hours)
    ttl = item["ttl_hours"] if item["ttl_hours"] is not None else cfg["ttl_hours"]
    half_life = max(0.05, cfg["half_life_hours"])
    recency = math.pow(0.5, age / half_life)
    freq_score = min(1.0, math.log1p(item["access_count"]) / math.log1p(10.0))
    composite = (
        weights["recency"] * recency
        + weights["salience"] * item["salience"]
        + weights["frequency"] * freq_score
    )
    if item["pinned"]:
        composite = max(composite, 0.95)
    expired = (not item["pinned"]) and (age >= ttl)
    return {
        **item,
        "effective_age_hours": round(age, 3),
        "effective_ttl_hours": round(ttl, 3),
        "recency_score": round(recency, 4),
        "frequency_score": round(freq_score, 4),
        "retention_score": round(min(1.0, composite), 4),
        "ttl_expired": expired,
    }


def _tier_summary(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for tier in VALID_TIERS:
        subset = [r for r in records if r["tier"] == tier]
        summary[tier] = {
            "count": len(subset),
            "tokens": sum(r["tokens"] for r in subset),
            "pinned": sum(1 for r in subset if r["pinned"]),
        }
    return summary


def score_memory_entries(
    entries: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score memory entries by recency, salience, and access frequency."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    pol = _merge_policy(policy)
    wts = _normalize_weights(weights)
    scored = [_score_single(_normalize_entry(e, i), pol, wts) for i, e in enumerate(entries)]
    scored.sort(key=lambda r: (-r["retention_score"], r["id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "entry_count": len(scored),
        "weights": {k: round(v, 4) for k, v in wts.items()},
        "tier_summary": _tier_summary(scored),
        "scored_entries": scored,
    }


def plan_tier_transitions(
    entries: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify each memory entry into keep, promote, demote, or evict."""
    base = score_memory_entries(entries=entries, policy=policy, weights=weights)
    pol = _merge_policy(policy)
    actions: list[dict[str, Any]] = []
    counts = {"keep": 0, "promote": 0, "demote": 0, "evict": 0}

    for rec in base["scored_entries"]:
        tier = rec["tier"]
        cfg = pol[tier]
        score = rec["retention_score"]
        action = "keep"
        target_tier = tier
        reason = "within_tier_band"

        if rec["pinned"]:
            action = "keep"
            reason = "pinned_protected"
        elif rec["ttl_expired"]:
            action = "evict"
            target_tier = "dropped"
            reason = "ttl_expired"
        elif tier == "working":
            if score >= cfg["promote_score"] and rec["access_count"] >= cfg["promote_min_access"]:
                action = "promote"
                target_tier = "episodic"
                reason = "high_salience_and_reused"
            elif score <= cfg["evict_score"]:
                action = "evict"
                target_tier = "dropped"
                reason = "low_retention_score"
            elif score <= cfg["demote_score"]:
                action = "demote"
                target_tier = "episodic"
                reason = "cooling_from_working"
        elif tier == "episodic":
            if score >= cfg["promote_score"] and rec["access_count"] >= cfg["promote_min_access"]:
                action = "promote"
                target_tier = "semantic"
                reason = "consolidated_to_semantic"
            elif score <= cfg["evict_score"]:
                action = "evict"
                target_tier = "dropped"
                reason = "stale_episodic"
        elif tier == "semantic":
            if score <= cfg["evict_score"]:
                action = "evict"
                target_tier = "dropped"
                reason = "obsolete_semantic"
            elif score <= cfg["demote_score"]:
                action = "demote"
                target_tier = "episodic"
                reason = "decayed_semantic"

        counts[action] += 1
        actions.append({
            "id": rec["id"],
            "from_tier": tier,
            "to_tier": target_tier,
            "action": action,
            "reason": reason,
            "tokens": rec["tokens"],
            "retention_score": score,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "action_counts": counts,
        "tokens_reclaimed": sum(a["tokens"] for a in actions if a["action"] == "evict"),
        "transitions": actions,
    }


def enforce_tier_budgets(
    entries: list[dict[str, Any]],
    budgets: dict[str, int] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fit memory tiers inside token budgets by spilling lower-scored items downward or evicting."""
    cap_map = {tier: max(0, int((budgets or {}).get(tier, DEFAULT_BUDGETS[tier]))) for tier in VALID_TIERS}
    pol = _merge_policy(policy)
    wts = _normalize_weights(None)
    scored = [_score_single(_normalize_entry(e, i), pol, wts) for i, e in enumerate(entries)]

    buckets: dict[str, list[dict[str, Any]]] = {t: [] for t in VALID_TIERS}
    evicted: list[dict[str, Any]] = []
    spilled: list[dict[str, str]] = []

    for rec in scored:
        if rec["ttl_expired"]:
            evicted.append({"id": rec["id"], "tier": rec["tier"], "tokens": rec["tokens"], "reason": "ttl_expired"})
        else:
            buckets[rec["tier"]].append(rec)

    tier_order = ("working", "episodic", "semantic")
    for idx, tier in enumerate(tier_order):
        cap = cap_map[tier]
        items = buckets[tier]
        items.sort(key=lambda r: (0 if r["pinned"] else 1, -r["retention_score"], r["tokens"]))
        kept: list[dict[str, Any]] = []
        used = 0
        for rec in items:
            if rec["pinned"] or (used + rec["tokens"] <= cap):
                kept.append(rec)
                used += rec["tokens"]
            elif idx + 1 < len(tier_order):
                next_tier = tier_order[idx + 1]
                rec_copy = dict(rec)
                rec_copy["tier"] = next_tier
                buckets[next_tier].append(rec_copy)
                spilled.append({"id": rec["id"], "from_tier": tier, "to_tier": next_tier})
            else:
                evicted.append({"id": rec["id"], "tier": tier, "tokens": rec["tokens"], "reason": "budget_overflow"})
        buckets[tier] = kept

    tier_usage = {
        tier: {
            "budget_tokens": cap_map[tier],
            "used_tokens": sum(r["tokens"] for r in buckets[tier]),
            "entry_count": len(buckets[tier]),
            "entry_ids": [r["id"] for r in buckets[tier]],
            "over_budget": sum(r["tokens"] for r in buckets[tier]) > cap_map[tier],
        }
        for tier in VALID_TIERS
    }
    return {
        "plugin_id": PLUGIN_ID,
        "tier_usage": tier_usage,
        "spilled": spilled,
        "evicted": evicted,
        "evicted_tokens": sum(e["tokens"] for e in evicted),
    }


def simulate_ttl_horizon(
    entries: list[dict[str, Any]],
    horizons_hours: list[float] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project surviving entries and token footprint across future elapsed-hour checkpoints."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    pol = _merge_policy(policy)
    wts = _normalize_weights(None)
    normalized = [_normalize_entry(e, i) for i, e in enumerate(entries)]
    checkpoints = sorted({max(0.0, float(h)) for h in (horizons_hours or [0, 4, 24, 72, 168])})

    timeline: list[dict[str, Any]] = []
    for hrs in checkpoints:
        projected = [_score_single(item, pol, wts, extra_hours=hrs) for item in normalized]
        alive = [r for r in projected if not r["ttl_expired"]]
        avg_score = round(sum(r["retention_score"] for r in alive) / len(alive), 4) if alive else 0.0
        timeline.append({
            "horizon_hours": hrs,
            "alive_count": len(alive),
            "expired_count": len(projected) - len(alive),
            "alive_tokens": sum(r["tokens"] for r in alive),
            "avg_retention_score": avg_score,
            "by_tier_alive": {t: sum(1 for r in alive if r["tier"] == t) for t in VALID_TIERS},
        })

    return {
        "plugin_id": PLUGIN_ID,
        "initial_entries": len(normalized),
        "initial_tokens": sum(item["tokens"] for item in normalized),
        "timeline": timeline,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "score_memory_entries":
        return score_memory_entries(
            entries=args["entries"],
            policy=args.get("policy"),
            weights=args.get("weights"),
        )
    if name == "plan_tier_transitions":
        return plan_tier_transitions(
            entries=args["entries"],
            policy=args.get("policy"),
            weights=args.get("weights"),
        )
    if name == "enforce_tier_budgets":
        return enforce_tier_budgets(
            entries=args["entries"],
            budgets=args.get("budgets"),
            policy=args.get("policy"),
        )
    if name == "simulate_ttl_horizon":
        return simulate_ttl_horizon(
            entries=args["entries"],
            horizons_hours=args.get("horizons_hours"),
            policy=args.get("policy"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Tiered Working/Short/Long Memory Planner CLI")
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
