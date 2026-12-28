"""Pure-stdlib tiered memory storage capacity and compression planner."""

from __future__ import annotations

import argparse
import json
import sys
import zlib
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-mem-quota-planner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_tiers",
        "description": "Assign memory items into hot, warm, cold, or evict tiers based on age, access, and pins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "hot_days": {"type": "number"},
                "warm_days": {"type": "number"},
                "cold_days": {"type": "number"},
                "warm_compression": {"type": "number"},
                "cold_compression": {"type": "number"},
            },
            "required": ["memories"],
        },
    },
    {
        "name": "estimate_compression",
        "description": "Measure actual zlib compression ratios across sample memory payloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payloads": {"type": "array"},
                "level": {"type": "integer"},
            },
            "required": ["payloads"],
        },
    },
    {
        "name": "forecast_growth",
        "description": "Project monthly memory storage growth and detect quota exhaustion month.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_mb": {"type": "number"},
                "monthly_growth_mb": {"type": "number"},
                "monthly_growth_rate": {"type": "number"},
                "quota_mb": {"type": "number"},
                "months": {"type": "integer"},
                "compression_ratio": {"type": "number"},
            },
            "required": ["current_mb", "quota_mb"],
        },
    },
    {
        "name": "check_quotas",
        "description": "Evaluate memory tier counts and bytes against warning/hard-eviction quota limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "tier_quotas_bytes": {"type": "object"},
                "warn_ratio": {"type": "number"},
                "hot_days": {"type": "number"},
                "warm_days": {"type": "number"},
                "cold_days": {"type": "number"},
            },
            "required": ["memories", "tier_quotas_bytes"],
        },
    },
    {
        "name": "compare_tier_plans",
        "description": "Compare candidate retention plans on estimated monthly cost versus recall coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "memories": {"type": "array", "items": {"type": "object"}},
                "plans": {"type": "array", "items": {"type": "object"}},
                "cost_per_gb": {"type": "object"},
            },
            "required": ["memories", "plans"],
        },
    },
]


def _normalize_memories(memories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(memories, list):
        raise ValueError("memories must be a list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(memories):
        if not isinstance(raw, dict):
            raise ValueError(f"Memory entry {idx} must be an object")
        mid = str(raw.get("id", f"m-{idx + 1}")).strip()
        age = max(0.0, float(raw.get("age_days", 0.0)))
        access = max(0, int(raw.get("access_count", 0)))
        pinned = bool(raw.get("pinned", False))
        importance = max(0.0, min(1.0, float(raw.get("importance", 0.5))))
        if "bytes" in raw:
            size_b = max(1, int(raw["bytes"]))
        else:
            text = str(raw.get("text", "") or "")
            size_b = max(1, len(text.encode("utf-8")))
        out.append({
            "id": mid,
            "age_days": age,
            "access_count": access,
            "pinned": pinned,
            "importance": importance,
            "bytes": size_b,
        })
    return out


def assign_tiers(
    memories: list[dict[str, Any]],
    hot_days: float = 14.0,
    warm_days: float = 90.0,
    cold_days: float = 365.0,
    warm_compression: float = 0.55,
    cold_compression: float = 0.30,
) -> dict[str, Any]:
    """Classify memories into hot, warm, cold, or evict tiers and compute byte savings."""
    if not (0 < hot_days <= warm_days <= cold_days):
        raise ValueError("Tier thresholds must satisfy 0 < hot_days <= warm_days <= cold_days")
    if not (0.05 <= warm_compression <= 1.0 and 0.05 <= cold_compression <= 1.0):
        raise ValueError("Compression factors must be within [0.05, 1.0]")

    norm = _normalize_memories(memories)
    counts: Counter[str] = Counter()
    raw_bytes: Counter[str] = Counter()
    eff_bytes: Counter[str] = Counter()
    assignments: list[dict[str, Any]] = []

    for m in norm:
        if m["pinned"] or m["age_days"] <= hot_days or m["access_count"] >= 10:
            tier = "hot"
            factor = 1.0
        elif m["age_days"] <= warm_days or m["access_count"] >= 3 or m["importance"] >= 0.75:
            tier = "warm"
            factor = warm_compression
        elif m["age_days"] <= cold_days or m["importance"] >= 0.4:
            tier = "cold"
            factor = cold_compression
        else:
            tier = "evict"
            factor = 0.0
        stored = int(round(m["bytes"] * factor))
        counts[tier] += 1
        raw_bytes[tier] += m["bytes"]
        eff_bytes[tier] += stored
        assignments.append({
            "id": m["id"],
            "tier": tier,
            "raw_bytes": m["bytes"],
            "effective_bytes": stored,
        })

    total_raw = sum(raw_bytes.values())
    total_eff = sum(eff_bytes.values())
    return {
        "total_items": len(norm),
        "total_raw_bytes": total_raw,
        "total_effective_bytes": total_eff,
        "savings_ratio": round(1.0 - (total_eff / max(1, total_raw)), 4) if total_raw else 0.0,
        "counts_by_tier": {t: counts.get(t, 0) for t in ("hot", "warm", "cold", "evict")},
        "raw_bytes_by_tier": {t: raw_bytes.get(t, 0) for t in ("hot", "warm", "cold", "evict")},
        "effective_bytes_by_tier": {t: eff_bytes.get(t, 0) for t in ("hot", "warm", "cold", "evict")},
        "assignments": assignments,
    }


def estimate_compression(payloads: list[Any], level: int = 6) -> dict[str, Any]:
    """Measure real zlib compression ratio across sample payloads."""
    if not isinstance(payloads, list) or not payloads:
        raise ValueError("payloads must be a non-empty list")
    if level < 1 or level > 9:
        raise ValueError("zlib level must be between 1 and 9")
    raw_total = 0
    comp_total = 0
    samples = []
    for idx, item in enumerate(payloads):
        raw = json.dumps(item, ensure_ascii=False).encode("utf-8") if isinstance(item, (dict, list)) else str(item).encode("utf-8")
        comp = zlib.compress(raw, level=level)
        raw_total += len(raw)
        comp_total += len(comp)
        samples.append({
            "index": idx,
            "raw_bytes": len(raw),
            "compressed_bytes": len(comp),
            "ratio": round(len(comp) / max(1, len(raw)), 4),
        })
    return {
        "level": level,
        "sample_count": len(samples),
        "raw_bytes": raw_total,
        "compressed_bytes": comp_total,
        "compression_ratio": round(comp_total / max(1, raw_total), 4),
        "space_savings_ratio": round(1.0 - (comp_total / max(1, raw_total)), 4),
        "samples": samples[:20],
    }


def forecast_growth(
    current_mb: float,
    quota_mb: float,
    monthly_growth_mb: float = 0.0,
    monthly_growth_rate: float = 0.0,
    months: int = 12,
    compression_ratio: float = 1.0,
) -> dict[str, Any]:
    """Forecast monthly storage growth and report quota exhaustion month."""
    if current_mb < 0 or quota_mb <= 0:
        raise ValueError("current_mb must be >= 0 and quota_mb must be > 0")
    if months < 1 or months > 60:
        raise ValueError("months must be between 1 and 60")
    if not (0.05 <= compression_ratio <= 1.0):
        raise ValueError("compression_ratio must be within [0.05, 1.0]")

    timeline = []
    usage = float(current_mb)
    exhausted_month: int | None = None
    for m in range(months + 1):
        eff = usage * compression_ratio
        over = eff >= quota_mb
        if over and exhausted_month is None:
            exhausted_month = m
        timeline.append({
            "month": m,
            "raw_mb": round(usage, 2),
            "effective_mb": round(eff, 2),
            "utilization": round(eff / quota_mb, 4),
            "over_quota": over,
        })
        usage = usage * (1.0 + monthly_growth_rate) + monthly_growth_mb

    return {
        "quota_mb": quota_mb,
        "compression_ratio": compression_ratio,
        "months": months,
        "exhausted_month": exhausted_month,
        "final_effective_mb": timeline[-1]["effective_mb"],
        "timeline": timeline,
    }


def check_quotas(
    memories: list[dict[str, Any]],
    tier_quotas_bytes: dict[str, int],
    warn_ratio: float = 0.8,
    hot_days: float = 14.0,
    warm_days: float = 90.0,
    cold_days: float = 365.0,
) -> dict[str, Any]:
    """Evaluate tier byte usage against soft warning and hard eviction thresholds."""
    if not isinstance(tier_quotas_bytes, dict):
        raise ValueError("tier_quotas_bytes must be an object")
    if not (0.1 <= warn_ratio < 1.0):
        raise ValueError("warn_ratio must be within [0.1, 1.0)")
    tiered = assign_tiers(memories, hot_days=hot_days, warm_days=warm_days, cold_days=cold_days)
    alerts = []
    statuses: dict[str, dict[str, Any]] = {}
    for tier in ("hot", "warm", "cold"):
        used = tiered["effective_bytes_by_tier"][tier]
        limit = int(tier_quotas_bytes.get(tier, 0))
        if limit <= 0:
            statuses[tier] = {"used_bytes": used, "limit_bytes": 0, "status": "unbounded"}
            continue
        util = used / limit
        if util > 1.0:
            st = "exceeded"
            alerts.append({"tier": tier, "severity": "high", "over_by_bytes": used - limit})
        elif util >= warn_ratio:
            st = "warn"
            alerts.append({"tier": tier, "severity": "medium", "utilization": round(util, 4)})
        else:
            st = "ok"
        statuses[tier] = {
            "used_bytes": used,
            "limit_bytes": limit,
            "utilization": round(util, 4),
            "status": st,
        }
    return {
        "healthy": not any(a["severity"] == "high" for a in alerts),
        "warn_ratio": warn_ratio,
        "tiers": statuses,
        "alerts": alerts,
    }


def compare_tier_plans(
    memories: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    cost_per_gb: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compare retention plans on estimated monthly cost versus recall retention score."""
    if not isinstance(plans, list) or not plans:
        raise ValueError("plans must be a non-empty list")
    rates = {"hot": 0.25, "warm": 0.08, "cold": 0.02}
    if cost_per_gb:
        for k in ("hot", "warm", "cold"):
            if k in cost_per_gb:
                rates[k] = max(0.0, float(cost_per_gb[k]))

    norm = _normalize_memories(memories)
    total_importance = sum(m["importance"] + 0.1 for m in norm) or 1.0
    tier_recall = {"hot": 1.0, "warm": 0.90, "cold": 0.72, "evict": 0.0}
    results = []
    for idx, plan in enumerate(plans):
        if not isinstance(plan, dict):
            raise ValueError(f"Plan {idx} must be an object")
        name = str(plan.get("name", f"plan-{idx + 1}"))
        tiered = assign_tiers(
            memories,
            hot_days=float(plan.get("hot_days", 14.0)),
            warm_days=float(plan.get("warm_days", 90.0)),
            cold_days=float(plan.get("cold_days", 365.0)),
            warm_compression=float(plan.get("warm_compression", 0.55)),
            cold_compression=float(plan.get("cold_compression", 0.30)),
        )
        cost = sum(
            (tiered["effective_bytes_by_tier"][t] / (1024.0 ** 3)) * rates[t]
            for t in ("hot", "warm", "cold")
        )
        imp_map = {m["id"]: m["importance"] + 0.1 for m in norm}
        recall_score = sum(
            imp_map[a["id"]] * tier_recall[a["tier"]]
            for a in tiered["assignments"]
        ) / total_importance
        results.append({
            "name": name,
            "monthly_cost_est": round(cost, 6),
            "recall_retention_score": round(recall_score, 4),
            "effective_bytes": tiered["total_effective_bytes"],
            "savings_ratio": tiered["savings_ratio"],
            "evicted_count": tiered["counts_by_tier"]["evict"],
        })
    results.sort(key=lambda r: (-r["recall_retention_score"], r["monthly_cost_est"], r["name"]))
    return {"rates_per_gb": rates, "plans": results, "top_recall_plan": results[0]["name"]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "assign_tiers":
            result = assign_tiers(
                args["memories"],
                hot_days=float(args.get("hot_days", 14.0)),
                warm_days=float(args.get("warm_days", 90.0)),
                cold_days=float(args.get("cold_days", 365.0)),
                warm_compression=float(args.get("warm_compression", 0.55)),
                cold_compression=float(args.get("cold_compression", 0.30)),
            )
        elif tool_name == "estimate_compression":
            result = estimate_compression(args["payloads"], level=int(args.get("level", 6)))
        elif tool_name == "forecast_growth":
            result = forecast_growth(
                float(args["current_mb"]),
                float(args["quota_mb"]),
                monthly_growth_mb=float(args.get("monthly_growth_mb", 0.0)),
                monthly_growth_rate=float(args.get("monthly_growth_rate", 0.0)),
                months=int(args.get("months", 12)),
                compression_ratio=float(args.get("compression_ratio", 1.0)),
            )
        elif tool_name == "check_quotas":
            result = check_quotas(
                args["memories"],
                args["tier_quotas_bytes"],
                warn_ratio=float(args.get("warn_ratio", 0.8)),
                hot_days=float(args.get("hot_days", 14.0)),
                warm_days=float(args.get("warm_days", 90.0)),
                cold_days=float(args.get("cold_days", 365.0)),
            )
        elif tool_name == "compare_tier_plans":
            result = compare_tier_plans(
                args["memories"],
                args["plans"],
                cost_per_gb=args.get("cost_per_gb"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Tiered memory storage quota planner")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
