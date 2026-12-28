"""Cloud & AI Resource Tag Compliance Auditor (superai-finops-tag-drift).

Pure Python 3.12 stdlib MCP plugin auditing resource inventories against FinOps
tag regexes, allowed enums, and owner policies, detecting snapshot tag drift,
and quantifying unallocated-spend risk.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-finops-tag-drift"

DEFAULT_POLICY: list[dict[str, Any]] = [
    {"key": "owner", "required": True, "pattern": r"^[a-z0-9._-]+@[a-z0-9.-]+\.[a-z]{2,}$"},
    {"key": "env", "required": True, "allowed": ["prod", "staging", "dev", "sandbox"]},
    {"key": "cost_center", "required": True, "pattern": r"^cc-[0-9]{3,6}$"},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_tag_policy",
        "description": (
            "Audit multi-cloud or AI resources against FinOps tagging rules "
            "(required keys, regex patterns, allowed enums) and compute compliance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resources": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["resources"],
        },
    },
    {
        "name": "detect_tag_drift",
        "description": (
            "Compare baseline and current resource inventory snapshots to flag "
            "removed tags, mutated tag values, and newly added untagged resources."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_resources": {"type": "array", "items": {"type": "object"}},
                "current_resources": {"type": "array", "items": {"type": "object"}},
                "tracked_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["baseline_resources", "current_resources"],
        },
    },
    {
        "name": "summarize_unallocated_risk",
        "description": (
            "Aggregate non-compliant monthly spend by provider, region, or "
            "resource_type and rank highest-risk buckets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resources": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "array", "items": {"type": "object"}},
                "group_by": {"type": "string", "default": "provider"},
            },
            "required": ["resources"],
        },
    },
    {
        "name": "build_remediation_checklist",
        "description": (
            "Generate a prioritized remediation checklist ordering non-compliant "
            "resources by monthly spend exposure."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "resources": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer", "minimum": 1, "default": 20},
            },
            "required": ["resources"],
        },
    },
]


def _num(val: Any, name: str) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out) or out < 0.0:
        raise ValueError(f"Field '{name}' must be finite and >= 0.")
    return out


def _compile_policy(policy: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    raw_rules = policy if policy else DEFAULT_POLICY
    compiled: list[dict[str, Any]] = []
    for idx, rule in enumerate(raw_rules):
        if not isinstance(rule, dict) or "key" not in rule:
            raise ValueError(f"policy[{idx}] must include 'key'.")
        pat_str = rule.get("pattern")
        regex = re.compile(str(pat_str)) if pat_str else None
        allowed = {str(v).lower() for v in rule.get("allowed", [])} if rule.get("allowed") else None
        compiled.append(
            {
                "key": str(rule["key"]),
                "required": bool(rule.get("required", True)),
                "regex": regex,
                "allowed": allowed,
            }
        )
    return compiled


def evaluate_tag_policy(
    resources: list[dict[str, Any]],
    policy: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate a list of resources against a FinOps tag compliance policy."""
    if not isinstance(resources, list) or not resources:
        raise ValueError("'resources' must be a non-empty list.")
    rules = _compile_policy(policy)

    total_spend = 0.0
    compliant_spend = 0.0
    compliant_count = 0
    violations: list[dict[str, Any]] = []

    for idx, res in enumerate(resources):
        if not isinstance(res, dict):
            raise ValueError(f"resources[{idx}] must be an object.")
        rid = str(res.get("id", f"res_{idx}"))
        cost = _num(res.get("monthly_cost_usd", 0.0), f"{rid}.monthly_cost_usd")
        tags = res.get("tags") or {}
        if not isinstance(tags, dict):
            tags = {}
        total_spend += cost

        issues: list[dict[str, str]] = []
        for rule in rules:
            key = rule["key"]
            raw = tags.get(key)
            val = str(raw).strip() if raw is not None else ""
            if not val:
                if rule["required"]:
                    issues.append({"key": key, "reason": "missing"})
                continue
            if rule["allowed"] is not None and val.lower() not in rule["allowed"]:
                issues.append({"key": key, "reason": "invalid_enum", "value": val})
            elif rule["regex"] is not None and not rule["regex"].match(val):
                issues.append({"key": key, "reason": "pattern_mismatch", "value": val})

        if not issues:
            compliant_count += 1
            compliant_spend += cost
        else:
            violations.append(
                {
                    "id": rid,
                    "provider": str(res.get("provider", "unknown")),
                    "resource_type": str(res.get("resource_type", "generic")),
                    "monthly_cost_usd": round(cost, 2),
                    "issues": issues,
                }
            )

    spend_cov = (compliant_spend / total_spend * 100.0) if total_spend > 0 else 100.0
    res_cov = (compliant_count / len(resources)) * 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "resources_audited": len(resources),
        "compliant_resources": compliant_count,
        "resource_compliance_pct": round(res_cov, 2),
        "total_monthly_spend_usd": round(total_spend, 2),
        "compliant_spend_usd": round(compliant_spend, 2),
        "unallocated_risk_spend_usd": round(total_spend - compliant_spend, 2),
        "spend_compliance_pct": round(spend_cov, 2),
        "violation_count": len(violations),
        "violations": violations,
    }


def detect_tag_drift(
    baseline_resources: list[dict[str, Any]],
    current_resources: list[dict[str, Any]],
    tracked_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Detect removed, mutated, or newly missing tags across two snapshots."""
    if not isinstance(baseline_resources, list) or not isinstance(current_resources, list):
        raise ValueError("'baseline_resources' and 'current_resources' must be lists.")

    base_map = {str(r["id"]): r for r in baseline_resources if isinstance(r, dict) and "id" in r}
    curr_map = {str(r["id"]): r for r in current_resources if isinstance(r, dict) and "id" in r}
    keys_filter = set(str(k) for k in tracked_keys) if tracked_keys else None

    drift_events: list[dict[str, Any]] = []
    counts = {"tag_removed": 0, "tag_mutated": 0, "tag_added": 0, "new_untagged_resource": 0}

    for rid, curr in sorted(curr_map.items()):
        c_tags = curr.get("tags") or {}
        if rid not in base_map:
            if not c_tags or (keys_filter and not (keys_filter & set(c_tags.keys()))):
                counts["new_untagged_resource"] += 1
                drift_events.append(
                    {
                        "resource_id": rid,
                        "kind": "new_untagged_resource",
                        "monthly_cost_usd": round(_num(curr.get("monthly_cost_usd", 0.0), "cost"), 2),
                    }
                )
            continue

        b_tags = base_map[rid].get("tags") or {}
        all_keys = sorted((set(b_tags.keys()) | set(c_tags.keys())) & (keys_filter if keys_filter else set(b_tags.keys()) | set(c_tags.keys())))
        for key in all_keys:
            in_b = key in b_tags and str(b_tags[key]).strip() != ""
            in_c = key in c_tags and str(c_tags[key]).strip() != ""
            if in_b and not in_c:
                counts["tag_removed"] += 1
                drift_events.append({"resource_id": rid, "kind": "tag_removed", "key": key, "old_value": str(b_tags[key])})
            elif not in_b and in_c:
                counts["tag_added"] += 1
                drift_events.append({"resource_id": rid, "kind": "tag_added", "key": key, "new_value": str(c_tags[key])})
            elif in_b and in_c and str(b_tags[key]) != str(c_tags[key]):
                counts["tag_mutated"] += 1
                drift_events.append(
                    {
                        "resource_id": rid,
                        "kind": "tag_mutated",
                        "key": key,
                        "old_value": str(b_tags[key]),
                        "new_value": str(c_tags[key]),
                    }
                )

    return {
        "plugin_id": PLUGIN_ID,
        "resources_compared": len(curr_map),
        "drift_count": len(drift_events),
        "counts": counts,
        "drift_events": drift_events,
    }


def summarize_unallocated_risk(
    resources: list[dict[str, Any]],
    policy: list[dict[str, Any]] | None = None,
    group_by: str = "provider",
) -> dict[str, Any]:
    """Summarize non-compliant spend grouped by provider, region, or resource_type."""
    audit = evaluate_tag_policy(resources, policy=policy)
    viol_ids = {v["id"] for v in audit["violations"]}

    buckets: dict[str, dict[str, Any]] = {}
    for res in resources:
        rid = str(res.get("id", ""))
        cost = _num(res.get("monthly_cost_usd", 0.0), "monthly_cost_usd")
        grp = str(res.get(group_by, "unknown")).lower()
        b = buckets.setdefault(grp, {"group": grp, "total_spend_usd": 0.0, "unallocated_spend_usd": 0.0, "violation_count": 0})
        b["total_spend_usd"] += cost
        if rid in viol_ids:
            b["unallocated_spend_usd"] += cost
            b["violation_count"] += 1

    ranked = sorted(buckets.values(), key=lambda x: x["unallocated_spend_usd"], reverse=True)
    for row in ranked:
        row["total_spend_usd"] = round(row["total_spend_usd"], 2)
        row["unallocated_spend_usd"] = round(row["unallocated_spend_usd"], 2)
        row["unallocated_pct"] = round(
            (row["unallocated_spend_usd"] / row["total_spend_usd"] * 100.0), 2
        ) if row["total_spend_usd"] > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "group_by": group_by,
        "total_unallocated_usd": audit["unallocated_risk_spend_usd"],
        "buckets": ranked,
    }


def build_remediation_checklist(
    resources: list[dict[str, Any]],
    policy: list[dict[str, Any]] | None = None,
    top_n: int = 20,
) -> dict[str, Any]:
    """Produce a spend-prioritized checklist for fixing tag violations."""
    audit = evaluate_tag_policy(resources, policy=policy)
    ordered = sorted(audit["violations"], key=lambda v: v["monthly_cost_usd"], reverse=True)[: max(1, int(top_n))]
    actions = [
        {
            "priority": idx + 1,
            "resource_id": item["id"],
            "monthly_cost_usd": item["monthly_cost_usd"],
            "fix_keys": [iss["key"] for iss in item["issues"]],
            "issues": item["issues"],
        }
        for idx, item in enumerate(ordered)
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "total_violations": audit["violation_count"],
        "checklist_count": len(actions),
        "actions": actions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "evaluate_tag_policy":
        return evaluate_tag_policy(resources=args.get("resources", []), policy=args.get("policy"))
    if name == "detect_tag_drift":
        return detect_tag_drift(
            baseline_resources=args.get("baseline_resources", []),
            current_resources=args.get("current_resources", []),
            tracked_keys=args.get("tracked_keys"),
        )
    if name == "summarize_unallocated_risk":
        return summarize_unallocated_risk(
            resources=args.get("resources", []),
            policy=args.get("policy"),
            group_by=str(args.get("group_by", "provider")),
        )
    if name == "build_remediation_checklist":
        return build_remediation_checklist(
            resources=args.get("resources", []),
            policy=args.get("policy"),
            top_n=int(args.get("top_n", 20)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Cloud & AI Resource Tag Compliance Auditor CLI")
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
