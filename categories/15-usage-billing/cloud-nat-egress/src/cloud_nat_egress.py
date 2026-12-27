"""NAT Gateway vs VPC Endpoint Cost Optimizer (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cloud-nat-egress"

ENDPOINT_TYPES = ("gateway", "interface")
HOURS_PER_MONTH = 730.0


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def compare_nat_vs_endpoint(
    monthly_gb: float,
    endpoint_type: str = "interface",
    az_count: int = 2,
    nat_per_gb_usd: float = 0.045,
    endpoint_hourly_per_az_usd: float = 0.01,
    endpoint_per_gb_usd: float = 0.01,
) -> dict[str, Any]:
    """Compare incremental NAT data-processing cost vs VPC gateway or interface endpoint."""
    if endpoint_type not in ENDPOINT_TYPES:
        raise ValueError(f"endpoint_type must be one of {ENDPOINT_TYPES}")
    gb = _require_non_negative(monthly_gb, "monthly_gb")
    azs = _require_positive_int(az_count, "az_count")
    nat_gb_rate = _require_non_negative(nat_per_gb_usd, "nat_per_gb_usd")
    ep_hr_rate = _require_non_negative(endpoint_hourly_per_az_usd, "endpoint_hourly_per_az_usd")
    ep_gb_rate = _require_non_negative(endpoint_per_gb_usd, "endpoint_per_gb_usd")

    nat_proc_cost = gb * nat_gb_rate
    if endpoint_type == "gateway":
        ep_fixed = 0.0
        ep_var = 0.0
        breakeven_gb: float | None = 0.0
    else:
        ep_fixed = azs * HOURS_PER_MONTH * ep_hr_rate
        ep_var = gb * ep_gb_rate
        breakeven_gb = (ep_fixed / (nat_gb_rate - ep_gb_rate)) if nat_gb_rate > ep_gb_rate else None

    ep_total = ep_fixed + ep_var
    savings = nat_proc_cost - ep_total
    recommend = "switch_to_endpoint" if savings > 0.0 else "keep_on_nat"
    return {
        "plugin_id": PLUGIN_ID,
        "endpoint_type": endpoint_type,
        "az_count": azs,
        "monthly_gb": round(gb, 2),
        "nat_processing_cost_usd": round(nat_proc_cost, 2),
        "endpoint_fixed_cost_usd": round(ep_fixed, 2),
        "endpoint_processing_cost_usd": round(ep_var, 2),
        "endpoint_total_cost_usd": round(ep_total, 2),
        "monthly_savings_usd": round(savings, 2),
        "annual_savings_usd": round(savings * 12.0, 2),
        "breakeven_monthly_gb": round(breakeven_gb, 1) if breakeven_gb is not None else None,
        "recommendation": recommend,
    }


def audit_service_endpoints(
    services: list[dict[str, Any]],
    az_count: int = 2,
    nat_per_gb_usd: float = 0.045,
) -> dict[str, Any]:
    """Audit multiple destination services and rank highest-savings endpoint migrations."""
    if not isinstance(services, list) or not services:
        raise ValueError("services must be a non-empty list")
    rows: list[dict[str, Any]] = []
    tot_savings = 0.0
    seen: set[str] = set()
    for idx, svc in enumerate(services):
        if not isinstance(svc, dict):
            raise ValueError(f"services[{idx}] must be an object")
        name = str(svc.get("service", "")).strip()
        if not name:
            raise ValueError(f"services[{idx}].service is required")
        if name in seen:
            raise ValueError(f"Duplicate service: {name}")
        seen.add(name)
        res = compare_nat_vs_endpoint(
            monthly_gb=svc.get("monthly_gb", 0.0),
            endpoint_type=svc.get("endpoint_type", "interface"),
            az_count=svc.get("az_count", az_count),
            nat_per_gb_usd=nat_per_gb_usd,
            endpoint_hourly_per_az_usd=svc.get("endpoint_hourly_per_az_usd", 0.01),
            endpoint_per_gb_usd=svc.get("endpoint_per_gb_usd", 0.01),
        )
        if res["monthly_savings_usd"] > 0.0:
            tot_savings += res["monthly_savings_usd"]
        rows.append(
            {
                "service": name,
                "endpoint_type": res["endpoint_type"],
                "monthly_gb": res["monthly_gb"],
                "nat_cost_usd": res["nat_processing_cost_usd"],
                "endpoint_cost_usd": res["endpoint_total_cost_usd"],
                "monthly_savings_usd": res["monthly_savings_usd"],
                "recommendation": res["recommendation"],
            }
        )
    rows.sort(key=lambda r: (-r["monthly_savings_usd"], r["service"]))
    return {
        "plugin_id": PLUGIN_ID,
        "service_count": len(rows),
        "switch_recommended_count": sum(1 for r in rows if r["recommendation"] == "switch_to_endpoint"),
        "total_monthly_savings_usd": round(tot_savings, 2),
        "total_annual_savings_usd": round(tot_savings * 12.0, 2),
        "services": rows,
    }


def calculate_nat_fleet_bill(
    nat_gateways: int,
    total_monthly_gb: float,
    nat_hourly_usd: float = 0.045,
    nat_per_gb_usd: float = 0.045,
) -> dict[str, Any]:
    """Calculate total monthly and annual NAT gateway fixed plus processing spend."""
    count = _require_positive_int(nat_gateways, "nat_gateways")
    gb = _require_non_negative(total_monthly_gb, "total_monthly_gb")
    hr_rate = _require_non_negative(nat_hourly_usd, "nat_hourly_usd")
    gb_rate = _require_non_negative(nat_per_gb_usd, "nat_per_gb_usd")

    fixed = count * HOURS_PER_MONTH * hr_rate
    variable = gb * gb_rate
    total = fixed + variable
    return {
        "plugin_id": PLUGIN_ID,
        "nat_gateways": count,
        "fixed_monthly_usd": round(fixed, 2),
        "processing_monthly_usd": round(variable, 2),
        "total_monthly_usd": round(total, 2),
        "total_annual_usd": round(total * 12.0, 2),
        "processing_share_pct": round((variable / total) * 100.0, 2) if total > 0.0 else 0.0,
    }


def find_interface_breakeven(
    az_counts: list[int] | None = None,
    nat_per_gb_usd: float = 0.045,
    endpoint_hourly_per_az_usd: float = 0.01,
    endpoint_per_gb_usd: float = 0.01,
) -> dict[str, Any]:
    """Solve break-even monthly GB for paid interface endpoints across AZ counts."""
    if az_counts is None:
        azs = [1, 2, 3, 4]
    else:
        if not isinstance(azs := az_counts, list) or not azs:
            raise ValueError("az_counts must be a non-empty list")
        azs = [_require_positive_int(a, "az_counts[]") for a in azs]

    rows: list[dict[str, Any]] = []
    for az in sorted(set(azs)):
        cmp_res = compare_nat_vs_endpoint(
            monthly_gb=0.0,
            endpoint_type="interface",
            az_count=az,
            nat_per_gb_usd=nat_per_gb_usd,
            endpoint_hourly_per_az_usd=endpoint_hourly_per_az_usd,
            endpoint_per_gb_usd=endpoint_per_gb_usd,
        )
        rows.append(
            {
                "az_count": az,
                "endpoint_fixed_monthly_usd": cmp_res["endpoint_fixed_cost_usd"],
                "breakeven_monthly_gb": cmp_res["breakeven_monthly_gb"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "thresholds": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_nat_vs_endpoint",
        "description": "Compare NAT gateway data processing cost vs VPC gateway or interface endpoint.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_gb"],
            "properties": {
                "monthly_gb": {"type": "number", "minimum": 0},
                "endpoint_type": {"type": "string", "enum": list(ENDPOINT_TYPES), "default": "interface"},
                "az_count": {"type": "integer", "default": 2},
                "nat_per_gb_usd": {"type": "number", "default": 0.045},
            },
        },
    },
    {
        "name": "audit_service_endpoints",
        "description": "Audit multiple traffic destinations and rank highest-ROI VPC endpoint moves.",
        "inputSchema": {
            "type": "object",
            "required": ["services"],
            "properties": {
                "services": {"type": "array", "minItems": 1},
                "az_count": {"type": "integer", "default": 2},
                "nat_per_gb_usd": {"type": "number", "default": 0.045},
            },
        },
    },
    {
        "name": "calculate_nat_fleet_bill",
        "description": "Compute monthly and annual NAT gateway fixed plus processing spend.",
        "inputSchema": {
            "type": "object",
            "required": ["nat_gateways", "total_monthly_gb"],
            "properties": {
                "nat_gateways": {"type": "integer", "minimum": 1},
                "total_monthly_gb": {"type": "number", "minimum": 0},
                "nat_hourly_usd": {"type": "number", "default": 0.045},
                "nat_per_gb_usd": {"type": "number", "default": 0.045},
            },
        },
    },
    {
        "name": "find_interface_breakeven",
        "description": "Solve break-even monthly GB for interface endpoints across AZ counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "az_counts": {"type": "array", "items": {"type": "integer"}},
                "nat_per_gb_usd": {"type": "number", "default": 0.045},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the NAT vs VPC endpoint optimizer."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compare_nat_vs_endpoint":
        return compare_nat_vs_endpoint(**args)
    if name == "audit_service_endpoints":
        return audit_service_endpoints(**args)
    if name == "calculate_nat_fleet_bill":
        return calculate_nat_fleet_bill(**args)
    if name == "find_interface_breakeven":
        return find_interface_breakeven(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="NAT Gateway vs VPC Endpoint Optimizer")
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
