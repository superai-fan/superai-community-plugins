"""FinOps Cost-Center Allocation & Tag Auditor (superai-cost-alloc-tagger).

Pure Python 3.12 stdlib MCP plugin auditing usage records for missing or invalid
cost tags and proportionally allocating shared infrastructure spend across cost
centers.
"""

from __future__ import annotations

import argparse
import decimal
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cost-alloc-tagger"

DEFAULT_REQUIRED_TAGS = ["team", "env", "project"]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tag_compliance",
        "description": (
            "Audit billing records for missing required tags and invalid tag "
            "taxonomy values, returning coverage percentages and untagged spend."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "required_tags": {"type": "array", "items": {"type": "string"}},
                "allowed_values": {"type": "object"},
                "case_sensitive": {"type": "boolean", "default": False},
            },
            "required": ["records"],
        },
    },
    {
        "name": "allocate_shared_costs",
        "description": (
            "Allocate shared infrastructure spend across cost centers using "
            "proportional_direct, even, or custom_weights strategies with exact rounding."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "group_by_tag": {"type": "string", "default": "team"},
                "strategy": {
                    "type": "string",
                    "enum": ["proportional_direct", "even", "custom_weights"],
                    "default": "proportional_direct",
                },
                "custom_weights": {"type": "object"},
                "shared_tag_values": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["records"],
        },
    },
    {
        "name": "suggest_tag_backfill",
        "description": (
            "Suggest missing tag values for untagged billing records based on "
            "substring/keyword rules matched against resource or service names."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "rules": {"type": "array", "items": {"type": "object"}},
                "required_tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["records", "rules"],
        },
    },
    {
        "name": "generate_showback_report",
        "description": (
            "Generate a consolidated FinOps showback report combining tag "
            "compliance, shared-cost allocation, and environment breakdowns."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
                "required_tags": {"type": "array", "items": {"type": "string"}},
                "allowed_values": {"type": "object"},
                "group_by_tag": {"type": "string", "default": "team"},
                "strategy": {
                    "type": "string",
                    "enum": ["proportional_direct", "even", "custom_weights"],
                    "default": "proportional_direct",
                },
                "custom_weights": {"type": "object"},
            },
            "required": ["records"],
        },
    },
]


def _dec(val: Any, name: str) -> decimal.Decimal:
    try:
        out = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if not out.is_finite() or out < 0:
        raise ValueError(f"Field '{name}' must be finite and >= 0.")
    return out


def _cents(val: decimal.Decimal) -> float:
    return float(val.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP))


def audit_tag_compliance(
    records: list[dict[str, Any]],
    required_tags: list[str] | None = None,
    allowed_values: dict[str, list[str]] | None = None,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Audit billing records for missing tags and taxonomy violations."""
    if not isinstance(records, list) or not records:
        raise ValueError("'records' must be a non-empty list.")
    req_tags = list(required_tags) if required_tags else list(DEFAULT_REQUIRED_TAGS)
    allowed_map: dict[str, set[str]] = {}
    if allowed_values:
        for k, vals in allowed_values.items():
            allowed_map[str(k)] = {str(v) if case_sensitive else str(v).lower() for v in vals}

    total_spend = decimal.Decimal("0")
    compliant_spend = decimal.Decimal("0")
    compliant_count = 0
    missing_by_tag: dict[str, decimal.Decimal] = {t: decimal.Decimal("0") for t in req_tags}
    invalid_by_tag: dict[str, int] = {t: 0 for t in req_tags}
    violations: list[dict[str, Any]] = []

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"records[{idx}] must be an object.")
        cost = _dec(rec.get("cost_usd", 0), f"records[{idx}].cost_usd")
        tags = rec.get("tags") or {}
        if not isinstance(tags, dict):
            tags = {}
        total_spend += cost

        missing: list[str] = []
        invalid: list[str] = []
        for tag in req_tags:
            raw_val = tags.get(tag)
            val_str = str(raw_val).strip() if raw_val is not None else ""
            if not val_str:
                missing.append(tag)
                missing_by_tag[tag] += cost
                continue
            if tag in allowed_map:
                cmp_val = val_str if case_sensitive else val_str.lower()
                if cmp_val not in allowed_map[tag]:
                    invalid.append(tag)
                    invalid_by_tag[tag] += 1

        if not missing and not invalid:
            compliant_count += 1
            compliant_spend += cost
        else:
            violations.append(
                {
                    "index": idx,
                    "resource": str(rec.get("resource", f"item_{idx}")),
                    "cost_usd": _cents(cost),
                    "missing_tags": missing,
                    "invalid_tags": invalid,
                }
            )

    coverage_pct = float((compliant_spend / total_spend * decimal.Decimal("100"))) if total_spend > 0 else 100.0
    record_pct = (compliant_count / len(records)) * 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "records_audited": len(records),
        "compliant_records": compliant_count,
        "record_compliance_pct": round(record_pct, 2),
        "total_spend_usd": _cents(total_spend),
        "compliant_spend_usd": _cents(compliant_spend),
        "non_compliant_spend_usd": _cents(total_spend - compliant_spend),
        "spend_coverage_pct": round(coverage_pct, 2),
        "missing_spend_by_tag_usd": {k: _cents(v) for k, v in missing_by_tag.items()},
        "invalid_count_by_tag": invalid_by_tag,
        "violations": violations,
    }


def allocate_shared_costs(
    records: list[dict[str, Any]],
    group_by_tag: str = "team",
    strategy: str = "proportional_direct",
    custom_weights: dict[str, float] | None = None,
    shared_tag_values: list[str] | None = None,
) -> dict[str, Any]:
    """Allocate shared infrastructure spend across cost centers without rounding drift."""
    if not isinstance(records, list) or not records:
        raise ValueError("'records' must be a non-empty list.")
    if strategy not in {"proportional_direct", "even", "custom_weights"}:
        raise ValueError(f"Unsupported allocation strategy: {strategy!r}.")
    shared_markers = {str(v).lower() for v in (shared_tag_values or ["shared", "platform", "common", "untagged", ""])}

    direct_by_group: dict[str, decimal.Decimal] = {}
    shared_pool = decimal.Decimal("0")
    total_spend = decimal.Decimal("0")

    for idx, rec in enumerate(records):
        cost = _dec(rec.get("cost_usd", 0), f"records[{idx}].cost_usd")
        tags = rec.get("tags") or {}
        raw_owner = tags.get(group_by_tag) if isinstance(tags, dict) else None
        owner = str(raw_owner).strip().lower() if raw_owner is not None else ""
        total_spend += cost
        if owner in shared_markers:
            shared_pool += cost
        else:
            direct_by_group[owner] = direct_by_group.get(owner, decimal.Decimal("0")) + cost

    if not direct_by_group and not custom_weights:
        return {
            "plugin_id": PLUGIN_ID,
            "strategy": strategy,
            "total_spend_usd": _cents(total_spend),
            "shared_pool_usd": _cents(shared_pool),
            "unallocated_usd": _cents(shared_pool),
            "allocations": {},
        }

    if strategy == "custom_weights":
        if not custom_weights:
            raise ValueError("'custom_weights' is required when strategy='custom_weights'.")
        weight_map = {str(k).lower(): _dec(v, f"custom_weights.{k}") for k, v in custom_weights.items()}
        for owner in weight_map:
            direct_by_group.setdefault(owner, decimal.Decimal("0"))
    elif strategy == "even":
        weight_map = {owner: decimal.Decimal("1") for owner in direct_by_group}
    else:
        direct_sum = sum(direct_by_group.values(), decimal.Decimal("0"))
        if direct_sum > 0:
            weight_map = dict(direct_by_group)
        else:
            weight_map = {owner: decimal.Decimal("1") for owner in direct_by_group}

    total_weight = sum(weight_map.values(), decimal.Decimal("0"))
    if total_weight <= 0:
        raise ValueError("Allocation weights must sum to > 0.")

    owners = sorted(weight_map.keys())
    allocated_shared: dict[str, decimal.Decimal] = {}
    running_allocated = decimal.Decimal("0")
    shared_pool_cents = shared_pool.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP)

    for idx, owner in enumerate(owners):
        if idx == len(owners) - 1:
            share = shared_pool_cents - running_allocated
        else:
            raw_share = shared_pool_cents * (weight_map[owner] / total_weight)
            share = raw_share.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP)
            running_allocated += share
        allocated_shared[owner] = share

    allocations: dict[str, dict[str, float]] = {}
    for owner in owners:
        direct = direct_by_group.get(owner, decimal.Decimal("0"))
        shared_amt = allocated_shared.get(owner, decimal.Decimal("0"))
        combined = direct + shared_amt
        pct = float((combined / total_spend * decimal.Decimal("100"))) if total_spend > 0 else 0.0
        allocations[owner] = {
            "direct_usd": _cents(direct),
            "allocated_shared_usd": _cents(shared_amt),
            "total_usd": _cents(combined),
            "share_of_total_pct": round(pct, 2),
        }

    return {
        "plugin_id": PLUGIN_ID,
        "group_by_tag": group_by_tag,
        "strategy": strategy,
        "total_spend_usd": _cents(total_spend),
        "shared_pool_usd": _cents(shared_pool),
        "unallocated_usd": 0.0,
        "allocations": allocations,
    }


def suggest_tag_backfill(
    records: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    required_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Suggest missing tags by matching keyword rules against resource/service names."""
    if not isinstance(records, list) or not isinstance(rules, list):
        raise ValueError("'records' and 'rules' must be lists.")
    req_tags = list(required_tags) if required_tags else list(DEFAULT_REQUIRED_TAGS)

    suggestions: list[dict[str, Any]] = []
    matched_spend = decimal.Decimal("0")
    for idx, rec in enumerate(records):
        cost = _dec(rec.get("cost_usd", 0), f"records[{idx}].cost_usd")
        tags = dict(rec.get("tags") or {})
        missing = [t for t in req_tags if not str(tags.get(t, "")).strip()]
        if not missing:
            continue
        haystack = f"{rec.get('resource', '')} {rec.get('service', '')}".lower()
        proposed: dict[str, str] = {}
        matched_rule: str | None = None
        for rule in rules:
            needle = str(rule.get("match", "")).lower().strip()
            if needle and needle in haystack:
                matched_rule = needle
                for k, v in (rule.get("tags") or {}).items():
                    if k in missing:
                        proposed[k] = str(v)
                break
        if proposed:
            matched_spend += cost
            suggestions.append(
                {
                    "index": idx,
                    "resource": str(rec.get("resource", f"item_{idx}")),
                    "cost_usd": _cents(cost),
                    "matched_rule": matched_rule,
                    "suggested_tags": proposed,
                    "still_missing": [t for t in missing if t not in proposed],
                }
            )

    return {
        "plugin_id": PLUGIN_ID,
        "suggestion_count": len(suggestions),
        "remediable_spend_usd": _cents(matched_spend),
        "suggestions": suggestions,
    }


def generate_showback_report(
    records: list[dict[str, Any]],
    required_tags: list[str] | None = None,
    allowed_values: dict[str, list[str]] | None = None,
    group_by_tag: str = "team",
    strategy: str = "proportional_direct",
    custom_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Produce a consolidated showback report across compliance, allocation, and env."""
    compliance = audit_tag_compliance(records, required_tags=required_tags, allowed_values=allowed_values)
    allocation = allocate_shared_costs(
        records,
        group_by_tag=group_by_tag,
        strategy=strategy,
        custom_weights=custom_weights,
    )
    by_env: dict[str, decimal.Decimal] = {}
    for rec in records:
        cost = _dec(rec.get("cost_usd", 0), "cost_usd")
        env = str((rec.get("tags") or {}).get("env") or "untagged").strip().lower()
        by_env[env] = by_env.get(env, decimal.Decimal("0")) + cost

    return {
        "plugin_id": PLUGIN_ID,
        "compliance": compliance,
        "allocation": allocation,
        "spend_by_env_usd": {k: _cents(v) for k, v in sorted(by_env.items())},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_tag_compliance":
        return audit_tag_compliance(
            records=args.get("records", []),
            required_tags=args.get("required_tags"),
            allowed_values=args.get("allowed_values"),
            case_sensitive=bool(args.get("case_sensitive", False)),
        )
    if name == "allocate_shared_costs":
        return allocate_shared_costs(
            records=args.get("records", []),
            group_by_tag=str(args.get("group_by_tag", "team")),
            strategy=str(args.get("strategy", "proportional_direct")),
            custom_weights=args.get("custom_weights"),
            shared_tag_values=args.get("shared_tag_values"),
        )
    if name == "suggest_tag_backfill":
        return suggest_tag_backfill(
            records=args.get("records", []),
            rules=args.get("rules", []),
            required_tags=args.get("required_tags"),
        )
    if name == "generate_showback_report":
        return generate_showback_report(
            records=args.get("records", []),
            required_tags=args.get("required_tags"),
            allowed_values=args.get("allowed_values"),
            group_by_tag=str(args.get("group_by_tag", "team")),
            strategy=str(args.get("strategy", "proportional_direct")),
            custom_weights=args.get("custom_weights"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="FinOps Cost-Center Allocation & Tag Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
