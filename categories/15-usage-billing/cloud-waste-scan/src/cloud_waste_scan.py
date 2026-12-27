"""Orphan Volume, Snapshot & Idle-IP Auditor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-cloud-waste-scan"

RESOURCE_TYPES = ("volume", "snapshot", "static_ip", "load_balancer", "stopped_vm")
GROUP_BY_FIELDS = ("resource_type", "region", "owner")


@dataclass(frozen=True)
class CloudResource:
    """Validated cloud inventory entry for waste auditing."""

    resource_id: str
    resource_type: str
    region: str
    owner: str
    monthly_cost_usd: float
    age_days: int
    attached: bool
    requests_per_day: float
    size_gb: float
    protected: bool
    has_source_deleted: bool


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _parse_resources(raw: Any) -> list[CloudResource]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("resources must be a non-empty list")
    parsed: list[CloudResource] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"resources[{idx}] must be an object")
        rid = str(entry.get("resource_id", "")).strip()
        if not rid:
            raise ValueError(f"resources[{idx}].resource_id is required")
        if rid in seen:
            raise ValueError(f"Duplicate resource_id: {rid}")
        seen.add(rid)
        rtype = str(entry.get("resource_type", "")).strip().lower()
        if rtype not in RESOURCE_TYPES:
            raise ValueError(f"resources[{idx}].resource_type must be one of {RESOURCE_TYPES}")
        region = str(entry.get("region", "global")).strip() or "global"
        owner = str(entry.get("owner", "untagged")).strip() or "untagged"
        cost = _require_non_negative(entry.get("monthly_cost_usd", 0.0), f"resources[{idx}].monthly_cost_usd")
        age = _require_non_negative_int(entry.get("age_days", 0), f"resources[{idx}].age_days")
        attached = bool(entry.get("attached", True))
        rpd = _require_non_negative(entry.get("requests_per_day", 0.0), f"resources[{idx}].requests_per_day")
        size_gb = _require_non_negative(entry.get("size_gb", 0.0), f"resources[{idx}].size_gb")
        tags = entry.get("tags", {})
        protected = bool(entry.get("protected", False))
        if isinstance(tags, dict) and (str(tags.get("keep", "")).lower() == "true" or str(tags.get("do_not_delete", "")).lower() == "true"):
            protected = True
        src_deleted = bool(entry.get("source_deleted", False))
        parsed.append(
            CloudResource(
                resource_id=rid,
                resource_type=rtype,
                region=region,
                owner=owner,
                monthly_cost_usd=cost,
                age_days=age,
                attached=attached,
                requests_per_day=rpd,
                size_gb=size_gb,
                protected=protected,
                has_source_deleted=src_deleted,
            )
        )
    return parsed


def _evaluate_finding(
    res: CloudResource,
    unattached_volume_days: int,
    snapshot_max_age_days: int,
    idle_ip_days: int,
    stopped_vm_days: int,
    lb_min_rpd: float,
) -> tuple[bool, str, str]:
    """Return (is_waste, finding_reason, risk_level)."""
    if res.protected:
        return False, "protected_tag", "none"
    if res.resource_type == "volume":
        if not res.attached and res.age_days >= unattached_volume_days:
            risk = "low" if res.age_days >= unattached_volume_days * 2 else "medium"
            return True, "unattached_volume", risk
    elif res.resource_type == "snapshot":
        if res.has_source_deleted or res.age_days >= snapshot_max_age_days:
            reason = "orphan_snapshot_source_deleted" if res.has_source_deleted else "aged_snapshot"
            risk = "low" if res.age_days >= snapshot_max_age_days else "medium"
            return True, reason, risk
    elif res.resource_type == "static_ip":
        if not res.attached and res.age_days >= idle_ip_days:
            return True, "unassociated_static_ip", "low"
    elif res.resource_type == "load_balancer":
        if res.requests_per_day <= lb_min_rpd and res.age_days >= unattached_volume_days:
            return True, "zero_or_low_traffic_lb", "high"
    elif res.resource_type == "stopped_vm":
        if res.age_days >= stopped_vm_days:
            return True, "long_stopped_instance", "medium"
    return False, "active_or_recent", "none"


def scan_orphan_resources(
    resources: list[dict[str, Any]],
    unattached_volume_days: int = 14,
    snapshot_max_age_days: int = 90,
    idle_ip_days: int = 7,
    stopped_vm_days: int = 30,
    lb_min_requests_per_day: float = 0.0,
) -> dict[str, Any]:
    """Scan cloud inventory for orphan, aged, and idle cost waste."""
    records = _parse_resources(resources)
    v_days = _require_non_negative_int(unattached_volume_days, "unattached_volume_days")
    s_days = _require_non_negative_int(snapshot_max_age_days, "snapshot_max_age_days")
    ip_days = _require_non_negative_int(idle_ip_days, "idle_ip_days")
    vm_days = _require_non_negative_int(stopped_vm_days, "stopped_vm_days")
    lb_rpd = _require_non_negative(lb_min_requests_per_day, "lb_min_requests_per_day")

    findings: list[dict[str, Any]] = []
    total_spend = 0.0
    total_waste = 0.0
    protected_count = 0

    for res in records:
        total_spend += res.monthly_cost_usd
        is_waste, reason, risk = _evaluate_finding(res, v_days, s_days, ip_days, vm_days, lb_rpd)
        if res.protected:
            protected_count += 1
        if is_waste:
            total_waste += res.monthly_cost_usd
        findings.append(
            {
                "resource_id": res.resource_id,
                "resource_type": res.resource_type,
                "region": res.region,
                "owner": res.owner,
                "age_days": res.age_days,
                "size_gb": res.size_gb,
                "monthly_cost_usd": round(res.monthly_cost_usd, 2),
                "annual_cost_usd": round(res.monthly_cost_usd * 12.0, 2),
                "is_waste": is_waste,
                "reason": reason,
                "risk_level": risk,
            }
        )

    waste_items = [f for f in findings if f["is_waste"]]
    waste_items.sort(key=lambda f: (-f["monthly_cost_usd"], -f["age_days"], f["resource_id"]))
    waste_ratio = round((total_waste / total_spend) * 100.0, 2) if total_spend > 0.0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "scanned_count": len(records),
            "waste_count": len(waste_items),
            "protected_count": protected_count,
            "total_monthly_spend_usd": round(total_spend, 2),
            "total_monthly_waste_usd": round(total_waste, 2),
            "total_annual_waste_usd": round(total_waste * 12.0, 2),
            "waste_share_pct": waste_ratio,
        },
        "waste_findings": waste_items,
        "all_resources": findings,
    }


def summarize_waste_by_category(
    resources: list[dict[str, Any]],
    group_by: str = "resource_type",
    unattached_volume_days: int = 14,
    snapshot_max_age_days: int = 90,
) -> dict[str, Any]:
    """Aggregate monthly and annual waste by resource_type, region, or owner."""
    if group_by not in GROUP_BY_FIELDS:
        raise ValueError(f"group_by must be one of {GROUP_BY_FIELDS}")
    scan = scan_orphan_resources(
        resources=resources,
        unattached_volume_days=unattached_volume_days,
        snapshot_max_age_days=snapshot_max_age_days,
    )
    grouped: dict[str, dict[str, Any]] = {}
    for item in scan["waste_findings"]:
        key = item[group_by]
        bucket = grouped.setdefault(
            key,
            {"key": key, "resource_count": 0, "monthly_waste_usd": 0.0, "total_size_gb": 0.0},
        )
        bucket["resource_count"] += 1
        bucket["monthly_waste_usd"] += item["monthly_cost_usd"]
        bucket["total_size_gb"] += item["size_gb"]

    total_w = scan["summary"]["total_monthly_waste_usd"]
    rows = []
    for bucket in grouped.values():
        mw = bucket["monthly_waste_usd"]
        rows.append(
            {
                "key": bucket["key"],
                "resource_count": bucket["resource_count"],
                "total_size_gb": round(bucket["total_size_gb"], 1),
                "monthly_waste_usd": round(mw, 2),
                "annual_waste_usd": round(mw * 12.0, 2),
                "share_of_waste_pct": round((mw / total_w) * 100.0, 2) if total_w > 0.0 else 0.0,
            }
        )
    rows.sort(key=lambda r: (-r["monthly_waste_usd"], r["key"]))
    return {
        "plugin_id": PLUGIN_ID,
        "group_by": group_by,
        "group_count": len(rows),
        "total_monthly_waste_usd": total_w,
        "groups": rows,
    }


def generate_cleanup_plan(
    resources: list[dict[str, Any]],
    unattached_volume_days: int = 14,
    snapshot_max_age_days: int = 90,
) -> dict[str, Any]:
    """Build phased cleanup waves separating safe archival from manual review."""
    scan = scan_orphan_resources(
        resources=resources,
        unattached_volume_days=unattached_volume_days,
        snapshot_max_age_days=snapshot_max_age_days,
    )
    waves: dict[str, list[dict[str, Any]]] = {
        "wave_1_low_risk_cleanup": [],
        "wave_2_snapshot_then_delete": [],
        "wave_3_manual_owner_review": [],
        "protected_keep": [],
    }
    for item in scan["all_resources"]:
        if item["reason"] == "protected_tag":
            waves["protected_keep"].append(item)
        elif not item["is_waste"]:
            continue
        elif item["risk_level"] == "low":
            waves["wave_1_low_risk_cleanup"].append(item)
        elif item["risk_level"] == "medium":
            waves["wave_2_snapshot_then_delete"].append(item)
        else:
            waves["wave_3_manual_owner_review"].append(item)

    savings_by_wave = {
        name: round(sum(x["monthly_cost_usd"] for x in items), 2)
        for name, items in waves.items()
        if name != "protected_keep"
    }
    return {
        "plugin_id": PLUGIN_ID,
        "savings_by_wave_usd": savings_by_wave,
        "waves": waves,
    }


def score_hygiene_index(resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute a 0-100 cloud cost hygiene score across waste, age, and tagging."""
    scan = scan_orphan_resources(resources)
    all_res = scan["all_resources"]
    n = len(all_res)
    waste_pct = scan["summary"]["waste_share_pct"]
    untagged_cnt = sum(1 for r in all_res if r["owner"].lower() in ("untagged", "unknown", "none"))
    untagged_pct = (untagged_cnt / n) * 100.0
    aged_snaps = sum(1 for r in all_res if r["resource_type"] == "snapshot" and r["age_days"] >= 90)
    snap_penalty = min(20.0, aged_snaps * 5.0)
    waste_penalty = min(60.0, waste_pct * 1.2)
    tag_penalty = min(20.0, untagged_pct * 0.4)
    score = max(0.0, round(100.0 - waste_penalty - tag_penalty - snap_penalty, 1))
    grade = "A" if score >= 85 else ("B" if score >= 70 else ("C" if score >= 50 else "D"))
    return {
        "plugin_id": PLUGIN_ID,
        "hygiene_score": score,
        "grade": grade,
        "waste_share_pct": waste_pct,
        "untagged_share_pct": round(untagged_pct, 2),
        "aged_snapshot_count": aged_snaps,
        "penalties": {
            "waste_penalty": round(waste_penalty, 1),
            "tagging_penalty": round(tag_penalty, 1),
            "snapshot_age_penalty": round(snap_penalty, 1),
        },
    }


_RESOURCES_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["resource_id", "resource_type", "monthly_cost_usd"],
        "properties": {
            "resource_id": {"type": "string"},
            "resource_type": {"type": "string", "enum": list(RESOURCE_TYPES)},
            "region": {"type": "string"},
            "owner": {"type": "string"},
            "monthly_cost_usd": {"type": "number", "minimum": 0},
            "age_days": {"type": "integer", "minimum": 0},
            "attached": {"type": "boolean"},
            "requests_per_day": {"type": "number", "minimum": 0},
            "size_gb": {"type": "number", "minimum": 0},
            "protected": {"type": "boolean"},
            "source_deleted": {"type": "boolean"},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_orphan_resources",
        "description": "Detect orphan volumes, aged snapshots, idle IPs, and zero-traffic load balancers.",
        "inputSchema": {
            "type": "object",
            "required": ["resources"],
            "properties": {
                "resources": _RESOURCES_SCHEMA,
                "unattached_volume_days": {"type": "integer", "default": 14},
                "snapshot_max_age_days": {"type": "integer", "default": 90},
                "idle_ip_days": {"type": "integer", "default": 7},
                "stopped_vm_days": {"type": "integer", "default": 30},
            },
        },
    },
    {
        "name": "summarize_waste_by_category",
        "description": "Aggregate wasted spend grouped by resource_type, region, or owner.",
        "inputSchema": {
            "type": "object",
            "required": ["resources"],
            "properties": {
                "resources": _RESOURCES_SCHEMA,
                "group_by": {"type": "string", "enum": list(GROUP_BY_FIELDS), "default": "resource_type"},
            },
        },
    },
    {
        "name": "generate_cleanup_plan",
        "description": "Organize waste findings into safe phased cleanup waves protecting tagged items.",
        "inputSchema": {
            "type": "object",
            "required": ["resources"],
            "properties": {
                "resources": _RESOURCES_SCHEMA,
                "unattached_volume_days": {"type": "integer", "default": 14},
                "snapshot_max_age_days": {"type": "integer", "default": 90},
            },
        },
    },
    {
        "name": "score_hygiene_index",
        "description": "Compute a 0-100 cloud cost hygiene score across waste, tagging, and snapshot age.",
        "inputSchema": {
            "type": "object",
            "required": ["resources"],
            "properties": {"resources": _RESOURCES_SCHEMA},
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cloud waste scanner functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "scan_orphan_resources":
        return scan_orphan_resources(**args)
    if name == "summarize_waste_by_category":
        return summarize_waste_by_category(**args)
    if name == "generate_cleanup_plan":
        return generate_cleanup_plan(**args)
    if name == "score_hygiene_index":
        return score_hygiene_index(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Orphan Volume, Snapshot & Idle-IP Auditor")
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
