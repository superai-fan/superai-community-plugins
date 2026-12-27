"""Unallocated Cloud Spend & Tag Coverage Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-finops-alloc-qa"

DEFAULT_REQUIRED_TAGS = ("owner", "cost_center", "env")
INVALID_TAG_VALUES = frozenset({"", "none", "null", "unknown", "untagged", "n/a", "tbd"})


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _is_valid_tag(tags: dict[str, Any], key: str) -> bool:
    if key not in tags or tags[key] is None:
        return False
    val = str(tags[key]).strip().lower()
    return val not in INVALID_TAG_VALUES


def _parse_line_items(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("line_items must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"line_items[{idx}] must be an object")
        cost = _require_non_negative(entry.get("cost_usd", 0.0), f"line_items[{idx}].cost_usd")
        service = str(entry.get("service", "unknown")).strip() or "unknown"
        account = str(entry.get("account_id", "default")).strip() or "default"
        tags = entry.get("tags", {})
        if not isinstance(tags, dict):
            raise ValueError(f"line_items[{idx}].tags must be an object")
        parsed.append(
            {
                "id": str(entry.get("id", f"line-{idx}")),
                "service": service,
                "account_id": account,
                "cost_usd": cost,
                "tags": tags,
            }
        )
    return parsed


def _parse_required_tags(raw: list[str] | None) -> list[str]:
    if raw is None:
        return list(DEFAULT_REQUIRED_TAGS)
    if not isinstance(raw, list) or not raw:
        raise ValueError("required_tags must be a non-empty list")
    tags = [str(t).strip() for t in raw if str(t).strip()]
    if not tags:
        raise ValueError("required_tags must contain non-empty strings")
    return tags


def audit_tag_coverage(
    line_items: list[dict[str, Any]],
    required_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Measure dollar-weighted and count-weighted allocation tag coverage."""
    items = _parse_line_items(line_items)
    req_tags = _parse_required_tags(required_tags)

    total_spend = sum(i["cost_usd"] for i in items)
    fully_tagged_spend = 0.0
    fully_tagged_count = 0
    per_tag_spend = {t: 0.0 for t in req_tags}
    per_tag_count = {t: 0 for t in req_tags}

    for item in items:
        cost = item["cost_usd"]
        tags = item["tags"]
        all_ok = True
        for t in req_tags:
            if _is_valid_tag(tags, t):
                per_tag_spend[t] += cost
                per_tag_count[t] += 1
            else:
                all_ok = False
        if all_ok:
            fully_tagged_spend += cost
            fully_tagged_count += 1

    unallocated_spend = total_spend - fully_tagged_spend
    dollar_cov = round((fully_tagged_spend / total_spend) * 100.0, 2) if total_spend > 0.0 else 100.0
    count_cov = round((fully_tagged_count / len(items)) * 100.0, 2)

    if dollar_cov >= 90.0:
        maturity = "run"
    elif dollar_cov >= 70.0:
        maturity = "walk"
    else:
        maturity = "crawl"

    tag_breakdown = [
        {
            "tag": t,
            "dollar_coverage_pct": round((per_tag_spend[t] / total_spend) * 100.0, 2) if total_spend > 0.0 else 100.0,
            "count_coverage_pct": round((per_tag_count[t] / len(items)) * 100.0, 2),
            "missing_spend_usd": round(total_spend - per_tag_spend[t], 2),
        }
        for t in req_tags
    ]
    tag_breakdown.sort(key=lambda r: (-r["missing_spend_usd"], r["tag"]))

    return {
        "plugin_id": PLUGIN_ID,
        "required_tags": req_tags,
        "line_item_count": len(items),
        "fully_tagged_count": fully_tagged_count,
        "total_spend_usd": round(total_spend, 2),
        "allocated_spend_usd": round(fully_tagged_spend, 2),
        "unallocated_spend_usd": round(unallocated_spend, 2),
        "dollar_coverage_pct": dollar_cov,
        "unallocated_share_pct": round(100.0 - dollar_cov, 2),
        "count_coverage_pct": count_cov,
        "finops_maturity": maturity,
        "per_tag_coverage": tag_breakdown,
    }


def rank_unallocated_services(
    line_items: list[dict[str, Any]],
    required_tags: list[str] | None = None,
    group_by: str = "service",
) -> dict[str, Any]:
    """Rank services or accounts contributing the most unallocated spend."""
    if group_by not in ("service", "account_id"):
        raise ValueError("group_by must be 'service' or 'account_id'")
    items = _parse_line_items(line_items)
    req_tags = _parse_required_tags(required_tags)

    grouped: dict[str, dict[str, Any]] = {}
    tot_unalloc = 0.0
    for item in items:
        missing = [t for t in req_tags if not _is_valid_tag(item["tags"], t)]
        if not missing:
            continue
        key = item[group_by]
        tot_unalloc += item["cost_usd"]
        bucket = grouped.setdefault(
            key, {"key": key, "line_count": 0, "unallocated_usd": 0.0, "missing_tags": set()}
        )
        bucket["line_count"] += 1
        bucket["unallocated_usd"] += item["cost_usd"]
        bucket["missing_tags"].update(missing)

    rows = [
        {
            "key": b["key"],
            "line_count": b["line_count"],
            "unallocated_usd": round(b["unallocated_usd"], 2),
            "share_of_unallocated_pct": round((b["unallocated_usd"] / tot_unalloc) * 100.0, 2) if tot_unalloc > 0.0 else 0.0,
            "missing_tags": sorted(b["missing_tags"]),
        }
        for b in grouped.values()
    ]
    rows.sort(key=lambda r: (-r["unallocated_usd"], r["key"]))
    return {
        "plugin_id": PLUGIN_ID,
        "group_by": group_by,
        "total_unallocated_usd": round(tot_unalloc, 2),
        "offenders": rows,
    }


def suggest_default_allocations(
    line_items: list[dict[str, Any]],
    allocation_tag: str = "cost_center",
    required_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Re-allocate unallocated shared spend proportionally across tagged buckets."""
    items = _parse_line_items(line_items)
    req_tags = _parse_required_tags(required_tags)

    direct_by_bucket: dict[str, float] = {}
    unalloc_total = 0.0
    for item in items:
        tags = item["tags"]
        if all(_is_valid_tag(tags, t) for t in req_tags) and _is_valid_tag(tags, allocation_tag):
            key = str(tags[allocation_tag]).strip()
            direct_by_bucket[key] = direct_by_bucket.get(key, 0.0) + item["cost_usd"]
        else:
            unalloc_total += item["cost_usd"]

    direct_sum = sum(direct_by_bucket.values())
    allocations: list[dict[str, Any]] = []
    for key, direct in sorted(direct_by_bucket.items(), key=lambda kv: (-kv[1], kv[0])):
        share = (direct / direct_sum) if direct_sum > 0.0 else (1.0 / len(direct_by_bucket))
        absorbed = unalloc_total * share
        allocations.append(
            {
                allocation_tag: key,
                "direct_spend_usd": round(direct, 2),
                "absorbed_shared_usd": round(absorbed, 2),
                "reconciled_total_usd": round(direct + absorbed, 2),
                "share_pct": round(share * 100.0, 2),
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "allocation_tag": allocation_tag,
        "direct_total_usd": round(direct_sum, 2),
        "unallocated_pool_usd": round(unalloc_total, 2),
        "allocations": allocations,
    }


def score_allocation_trend(
    periods: list[dict[str, Any]],
    target_coverage_pct: float = 90.0,
) -> dict[str, Any]:
    """Evaluate monthly tag-coverage improvement trend against a governance target."""
    if not isinstance(periods, list) or not periods:
        raise ValueError("periods must be a non-empty list")
    target = _require_non_negative(target_coverage_pct, "target_coverage_pct")
    if target > 100.0:
        raise ValueError("target_coverage_pct must be <= 100")

    points: list[dict[str, Any]] = []
    for idx, entry in enumerate(periods):
        if not isinstance(entry, dict):
            raise ValueError(f"periods[{idx}] must be an object")
        cov = _require_non_negative(entry.get("dollar_coverage_pct", 0.0), f"periods[{idx}].dollar_coverage_pct")
        if cov > 100.0:
            raise ValueError(f"periods[{idx}].dollar_coverage_pct must be <= 100")
        points.append({"period": str(entry.get("period", f"P{idx + 1}")), "dollar_coverage_pct": cov})

    first_cov = points[0]["dollar_coverage_pct"]
    last_cov = points[-1]["dollar_coverage_pct"]
    net_delta = last_cov - first_cov
    gap = max(0.0, target - last_cov)
    avg_step = (net_delta / (len(points) - 1)) if len(points) > 1 else 0.0
    periods_to_target = (
        math.ceil(gap / avg_step) if (gap > 0.0 and avg_step > 0.0) else (0 if gap == 0.0 else None)
    )
    return {
        "plugin_id": PLUGIN_ID,
        "period_count": len(points),
        "latest_coverage_pct": round(last_cov, 2),
        "net_change_pp": round(net_delta, 2),
        "avg_change_per_period_pp": round(avg_step, 2),
        "gap_to_target_pp": round(gap, 2),
        "estimated_periods_to_target": periods_to_target,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tag_coverage",
        "description": "Audit dollar-weighted tag coverage, unallocated spend, and FinOps maturity.",
        "inputSchema": {
            "type": "object",
            "required": ["line_items"],
            "properties": {
                "line_items": {"type": "array", "minItems": 1},
                "required_tags": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "rank_unallocated_services",
        "description": "Rank services or accounts generating the most unallocated cloud spend.",
        "inputSchema": {
            "type": "object",
            "required": ["line_items"],
            "properties": {
                "line_items": {"type": "array", "minItems": 1},
                "required_tags": {"type": "array", "items": {"type": "string"}},
                "group_by": {"type": "string", "enum": ["service", "account_id"], "default": "service"},
            },
        },
    },
    {
        "name": "suggest_default_allocations",
        "description": "Distribute unallocated spend proportionally across tagged cost centers.",
        "inputSchema": {
            "type": "object",
            "required": ["line_items"],
            "properties": {
                "line_items": {"type": "array", "minItems": 1},
                "allocation_tag": {"type": "string", "default": "cost_center"},
                "required_tags": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "score_allocation_trend",
        "description": "Track multi-period dollar-weighted tag coverage trend vs governance target.",
        "inputSchema": {
            "type": "object",
            "required": ["periods"],
            "properties": {
                "periods": {"type": "array", "minItems": 1},
                "target_coverage_pct": {"type": "number", "default": 90.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the FinOps allocation auditor."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_tag_coverage":
        return audit_tag_coverage(**args)
    if name == "rank_unallocated_services":
        return rank_unallocated_services(**args)
    if name == "suggest_default_allocations":
        return suggest_default_allocations(**args)
    if name == "score_allocation_trend":
        return score_allocation_trend(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Unallocated Cloud Spend & Tag Coverage")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
