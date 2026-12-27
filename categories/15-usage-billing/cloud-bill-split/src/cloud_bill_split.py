"""Shared Kubernetes/Cluster Cost Splitter (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-cloud-bill-split"

IDLE_MODES = ("proportional", "unallocated_pool", "equal_split")


@dataclass(frozen=True)
class ClusterSpec:
    """Validated cluster bill and capacity inputs."""

    node_cost_usd: float
    storage_cost_usd: float
    network_cost_usd: float
    total_cpu_cores: float
    total_ram_gb: float
    cpu_cost_weight: float


@dataclass(frozen=True)
class NamespaceUsage:
    """Validated resource requests, actual usage, and storage for one namespace."""

    name: str
    cost_center: str
    cpu_request: float
    ram_request_gb: float
    cpu_used: float
    ram_used_gb: float
    storage_gb: float


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num <= 0.0:
        raise ValueError(f"{field} must be > 0")
    return num


def _require_unit_interval(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num > 1.0:
        raise ValueError(f"{field} must be between 0.0 and 1.0")
    return num


def _parse_cluster(raw: Any) -> ClusterSpec:
    if not isinstance(raw, dict):
        raise ValueError("cluster must be an object")
    node_cost = _require_non_negative(raw.get("node_cost_usd", 0.0), "cluster.node_cost_usd")
    storage_cost = _require_non_negative(raw.get("storage_cost_usd", 0.0), "cluster.storage_cost_usd")
    network_cost = _require_non_negative(raw.get("network_cost_usd", 0.0), "cluster.network_cost_usd")
    total_cpu = _require_positive(raw.get("total_cpu_cores"), "cluster.total_cpu_cores")
    total_ram = _require_positive(raw.get("total_ram_gb"), "cluster.total_ram_gb")
    cpu_weight = _require_unit_interval(raw.get("cpu_cost_weight", 0.6), "cluster.cpu_cost_weight")
    return ClusterSpec(
        node_cost_usd=node_cost,
        storage_cost_usd=storage_cost,
        network_cost_usd=network_cost,
        total_cpu_cores=total_cpu,
        total_ram_gb=total_ram,
        cpu_cost_weight=cpu_weight,
    )


def _parse_namespaces(raw: Any) -> list[NamespaceUsage]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("namespaces must be a non-empty list")
    parsed: list[NamespaceUsage] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"namespaces[{idx}] must be an object")
        name = str(entry.get("name", "")).strip()
        if not name:
            raise ValueError(f"namespaces[{idx}].name is required")
        if name in seen:
            raise ValueError(f"Duplicate namespace: {name}")
        seen.add(name)
        cost_center = str(entry.get("cost_center", "unassigned")).strip() or "unassigned"
        cpu_req = _require_non_negative(entry.get("cpu_request", 0.0), f"namespaces[{idx}].cpu_request")
        ram_req = _require_non_negative(entry.get("ram_request_gb", 0.0), f"namespaces[{idx}].ram_request_gb")
        cpu_used = _require_non_negative(entry.get("cpu_used", cpu_req), f"namespaces[{idx}].cpu_used")
        ram_used = _require_non_negative(entry.get("ram_used_gb", ram_req), f"namespaces[{idx}].ram_used_gb")
        storage_gb = _require_non_negative(entry.get("storage_gb", 0.0), f"namespaces[{idx}].storage_gb")
        parsed.append(
            NamespaceUsage(
                name=name,
                cost_center=cost_center,
                cpu_request=cpu_req,
                ram_request_gb=ram_req,
                cpu_used=cpu_used,
                ram_used_gb=ram_used,
                storage_gb=storage_gb,
            )
        )
    return parsed


def _effective_demand(
    ns: NamespaceUsage,
    usage_blend_weight: float,
) -> tuple[float, float]:
    """Blend requested vs actually used resources (max prevents bursting undercharge)."""
    cpu_basis = (1.0 - usage_blend_weight) * max(ns.cpu_request, ns.cpu_used) + usage_blend_weight * ns.cpu_used
    ram_basis = (1.0 - usage_blend_weight) * max(ns.ram_request_gb, ns.ram_used_gb) + usage_blend_weight * ns.ram_used_gb
    return cpu_basis, ram_basis


def allocate_cluster_costs(
    cluster: dict[str, Any],
    namespaces: list[dict[str, Any]],
    idle_mode: str = "proportional",
    usage_blend_weight: float = 0.0,
) -> dict[str, Any]:
    """Split cluster node, storage, network, and idle costs across namespaces."""
    if idle_mode not in IDLE_MODES:
        raise ValueError(f"idle_mode must be one of {IDLE_MODES}")
    spec = _parse_cluster(cluster)
    ns_list = _parse_namespaces(namespaces)
    blend = _require_unit_interval(usage_blend_weight, "usage_blend_weight")

    cpu_pool_usd = spec.node_cost_usd * spec.cpu_cost_weight
    ram_pool_usd = spec.node_cost_usd * (1.0 - spec.cpu_cost_weight)
    cpu_unit_cost = cpu_pool_usd / spec.total_cpu_cores
    ram_unit_cost = ram_pool_usd / spec.total_ram_gb

    direct_rows: list[dict[str, Any]] = []
    sum_cpu_basis = 0.0
    sum_ram_basis = 0.0
    total_storage_gb = sum(ns.storage_gb for ns in ns_list)

    for ns in ns_list:
        cpu_b, ram_b = _effective_demand(ns, blend)
        sum_cpu_basis += cpu_b
        sum_ram_basis += ram_b
        direct_rows.append(
            {
                "ns": ns,
                "cpu_basis": cpu_b,
                "ram_basis": ram_b,
            }
        )

    # Cap direct unit pool if namespace requests overcommit past physical cluster capacity
    cpu_scale = (spec.total_cpu_cores / sum_cpu_basis) if sum_cpu_basis > spec.total_cpu_cores else 1.0
    ram_scale = (spec.total_ram_gb / sum_ram_basis) if sum_ram_basis > spec.total_ram_gb else 1.0

    raw_direct_total = 0.0
    raw_net_total = 0.0
    total_basis_cost_weights: list[float] = []
    for row in direct_rows:
        cpu_cost = row["cpu_basis"] * cpu_scale * cpu_unit_cost
        ram_cost = row["ram_basis"] * ram_scale * ram_unit_cost
        ns: NamespaceUsage = row["ns"]
        storage_cost = (
            (ns.storage_gb / total_storage_gb) * spec.storage_cost_usd if total_storage_gb > 0.0 else 0.0
        )
        row["cpu_cost"] = cpu_cost
        row["ram_cost"] = ram_cost
        row["storage_cost"] = storage_cost
        direct_compute = cpu_cost + ram_cost
        total_basis_cost_weights.append(direct_compute)
        raw_direct_total += direct_compute

    weight_sum = sum(total_basis_cost_weights)
    for idx, row in enumerate(direct_rows):
        if weight_sum > 0.0:
            net_share = total_basis_cost_weights[idx] / weight_sum
        else:
            net_share = 1.0 / len(direct_rows)
        row["network_cost"] = net_share * spec.network_cost_usd
        raw_net_total += row["network_cost"]

    idle_compute_usd = max(0.0, spec.node_cost_usd - raw_direct_total)
    unallocated_storage_usd = spec.storage_cost_usd if total_storage_gb == 0.0 else 0.0
    total_idle_usd = idle_compute_usd + unallocated_storage_usd

    allocations: list[dict[str, Any]] = []
    allocated_sum = 0.0
    unallocated_pool_usd = 0.0

    for idx, row in enumerate(direct_rows):
        ns = row["ns"]
        if idle_mode == "proportional":
            share = (total_basis_cost_weights[idx] / weight_sum) if weight_sum > 0.0 else (1.0 / len(direct_rows))
            idle_alloc = total_idle_usd * share
        elif idle_mode == "equal_split":
            idle_alloc = total_idle_usd / len(direct_rows)
        else:
            idle_alloc = 0.0
        total_ns = row["cpu_cost"] + row["ram_cost"] + row["storage_cost"] + row["network_cost"] + idle_alloc
        allocated_sum += total_ns
        allocations.append(
            {
                "name": ns.name,
                "cost_center": ns.cost_center,
                "cpu_basis_cores": round(row["cpu_basis"], 4),
                "ram_basis_gb": round(row["ram_basis"], 4),
                "cpu_cost_usd": round(row["cpu_cost"], 2),
                "ram_cost_usd": round(row["ram_cost"], 2),
                "storage_cost_usd": round(row["storage_cost"], 2),
                "network_cost_usd": round(row["network_cost"], 2),
                "idle_cost_usd": round(idle_alloc, 2),
                "total_cost_usd": round(total_ns, 2),
            }
        )

    if idle_mode == "unallocated_pool":
        unallocated_pool_usd = total_idle_usd

    total_bill = spec.node_cost_usd + spec.storage_cost_usd + spec.network_cost_usd
    for item in allocations:
        item["share_of_bill_pct"] = round((item["total_cost_usd"] / total_bill) * 100.0, 2) if total_bill > 0.0 else 0.0
    allocations.sort(key=lambda item: (-item["total_cost_usd"], item["name"]))

    return {
        "plugin_id": PLUGIN_ID,
        "idle_mode": idle_mode,
        "usage_blend_weight": blend,
        "cluster_bill": {
            "node_cost_usd": round(spec.node_cost_usd, 2),
            "storage_cost_usd": round(spec.storage_cost_usd, 2),
            "network_cost_usd": round(spec.network_cost_usd, 2),
            "total_bill_usd": round(total_bill, 2),
            "idle_overhead_usd": round(total_idle_usd, 2),
            "idle_overhead_pct": round((total_idle_usd / total_bill) * 100.0, 2) if total_bill > 0.0 else 0.0,
            "unallocated_pool_usd": round(unallocated_pool_usd, 2),
        },
        "reconciled_total_usd": round(allocated_sum + unallocated_pool_usd, 2),
        "allocations": allocations,
    }


def analyze_idle_and_slack(
    cluster: dict[str, Any],
    namespaces: list[dict[str, Any]],
) -> dict[str, Any]:
    """Quantify unallocated cluster idle cost and per-namespace over-provisioning slack."""
    spec = _parse_cluster(cluster)
    ns_list = _parse_namespaces(namespaces)

    cpu_unit = (spec.node_cost_usd * spec.cpu_cost_weight) / spec.total_cpu_cores
    ram_unit = (spec.node_cost_usd * (1.0 - spec.cpu_cost_weight)) / spec.total_ram_gb

    total_cpu_req = sum(ns.cpu_request for ns in ns_list)
    total_ram_req = sum(ns.ram_request_gb for ns in ns_list)
    total_cpu_used = sum(ns.cpu_used for ns in ns_list)
    total_ram_used = sum(ns.ram_used_gb for ns in ns_list)

    unalloc_cpu = max(0.0, spec.total_cpu_cores - total_cpu_req)
    unalloc_ram = max(0.0, spec.total_ram_gb - total_ram_req)
    idle_cost = unalloc_cpu * cpu_unit + unalloc_ram * ram_unit

    slack_rows: list[dict[str, Any]] = []
    total_slack_usd = 0.0
    for ns in ns_list:
        cpu_slack = max(0.0, ns.cpu_request - ns.cpu_used)
        ram_slack = max(0.0, ns.ram_request_gb - ns.ram_used_gb)
        slack_usd = cpu_slack * cpu_unit + ram_slack * ram_unit
        total_slack_usd += slack_usd
        cpu_util = round((ns.cpu_used / ns.cpu_request) * 100.0, 2) if ns.cpu_request > 0.0 else 0.0
        ram_util = round((ns.ram_used_gb / ns.ram_request_gb) * 100.0, 2) if ns.ram_request_gb > 0.0 else 0.0
        slack_rows.append(
            {
                "name": ns.name,
                "cost_center": ns.cost_center,
                "cpu_slack_cores": round(cpu_slack, 3),
                "ram_slack_gb": round(ram_slack, 3),
                "cpu_utilization_pct": cpu_util,
                "ram_utilization_pct": ram_util,
                "estimated_slack_waste_usd": round(slack_usd, 2),
                "rightsize_flag": bool((ns.cpu_request > 0.0 and cpu_util < 50.0) or (ns.ram_request_gb > 0.0 and ram_util < 50.0)),
            }
        )
    slack_rows.sort(key=lambda r: (-r["estimated_slack_waste_usd"], r["name"]))

    return {
        "plugin_id": PLUGIN_ID,
        "cluster_utilization": {
            "cpu_requested_pct": round((total_cpu_req / spec.total_cpu_cores) * 100.0, 2),
            "cpu_used_pct": round((total_cpu_used / spec.total_cpu_cores) * 100.0, 2),
            "ram_requested_pct": round((total_ram_req / spec.total_ram_gb) * 100.0, 2),
            "ram_used_pct": round((total_ram_used / spec.total_ram_gb) * 100.0, 2),
            "unallocated_cpu_cores": round(unalloc_cpu, 3),
            "unallocated_ram_gb": round(unalloc_ram, 3),
            "unallocated_idle_cost_usd": round(idle_cost, 2),
        },
        "total_slack_waste_usd": round(total_slack_usd, 2),
        "total_recoverable_usd": round(idle_cost + total_slack_usd, 2),
        "namespaces": slack_rows,
    }


def compare_attribution_modes(
    cluster: dict[str, Any],
    namespaces: list[dict[str, Any]],
    usage_blend_weight: float = 0.0,
) -> dict[str, Any]:
    """Compare namespace chargeback totals across all idle-attribution modes."""
    results = {
        mode: allocate_cluster_costs(
            cluster=cluster,
            namespaces=namespaces,
            idle_mode=mode,
            usage_blend_weight=usage_blend_weight,
        )
        for mode in IDLE_MODES
    }
    by_ns: dict[str, dict[str, float]] = {}
    for mode, payload in results.items():
        for row in payload["allocations"]:
            entry = by_ns.setdefault(row["name"], {})
            entry[mode] = row["total_cost_usd"]

    comparison = []
    for name in sorted(by_ns):
        vals = by_ns[name]
        comparison.append(
            {
                "name": name,
                "proportional_usd": vals.get("proportional", 0.0),
                "unallocated_pool_usd": vals.get("unallocated_pool", 0.0),
                "equal_split_usd": vals.get("equal_split", 0.0),
                "max_spread_usd": round(max(vals.values()) - min(vals.values()), 2),
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "idle_overhead_usd": results["proportional"]["cluster_bill"]["idle_overhead_usd"],
        "unallocated_pool_remainder_usd": results["unallocated_pool"]["cluster_bill"]["unallocated_pool_usd"],
        "comparison": comparison,
    }


def aggregate_by_cost_center(
    cluster: dict[str, Any],
    namespaces: list[dict[str, Any]],
    idle_mode: str = "proportional",
    usage_blend_weight: float = 0.0,
) -> dict[str, Any]:
    """Roll up allocated namespace costs into owning cost centers."""
    split = allocate_cluster_costs(
        cluster=cluster,
        namespaces=namespaces,
        idle_mode=idle_mode,
        usage_blend_weight=usage_blend_weight,
    )
    grouped: dict[str, dict[str, Any]] = {}
    for row in split["allocations"]:
        cc = row["cost_center"]
        bucket = grouped.setdefault(
            cc,
            {
                "cost_center": cc,
                "namespace_count": 0,
                "namespaces": [],
                "direct_cost_usd": 0.0,
                "idle_cost_usd": 0.0,
                "total_cost_usd": 0.0,
            },
        )
        bucket["namespace_count"] += 1
        bucket["namespaces"].append(row["name"])
        bucket["direct_cost_usd"] += row["cpu_cost_usd"] + row["ram_cost_usd"] + row["storage_cost_usd"] + row["network_cost_usd"]
        bucket["idle_cost_usd"] += row["idle_cost_usd"]
        bucket["total_cost_usd"] += row["total_cost_usd"]

    total_bill = split["cluster_bill"]["total_bill_usd"]
    rows = []
    for bucket in grouped.values():
        rows.append(
            {
                "cost_center": bucket["cost_center"],
                "namespace_count": bucket["namespace_count"],
                "namespaces": sorted(bucket["namespaces"]),
                "direct_cost_usd": round(bucket["direct_cost_usd"], 2),
                "idle_cost_usd": round(bucket["idle_cost_usd"], 2),
                "total_cost_usd": round(bucket["total_cost_usd"], 2),
                "share_of_bill_pct": round((bucket["total_cost_usd"] / total_bill) * 100.0, 2) if total_bill > 0.0 else 0.0,
            }
        )
    rows.sort(key=lambda r: (-r["total_cost_usd"], r["cost_center"]))
    return {
        "plugin_id": PLUGIN_ID,
        "idle_mode": idle_mode,
        "total_bill_usd": total_bill,
        "unallocated_pool_usd": split["cluster_bill"]["unallocated_pool_usd"],
        "cost_centers": rows,
    }


_CLUSTER_SCHEMA = {
    "type": "object",
    "required": ["node_cost_usd", "total_cpu_cores", "total_ram_gb"],
    "properties": {
        "node_cost_usd": {"type": "number", "minimum": 0},
        "storage_cost_usd": {"type": "number", "minimum": 0},
        "network_cost_usd": {"type": "number", "minimum": 0},
        "total_cpu_cores": {"type": "number", "exclusiveMinimum": 0},
        "total_ram_gb": {"type": "number", "exclusiveMinimum": 0},
        "cpu_cost_weight": {"type": "number", "minimum": 0, "maximum": 1},
    },
}

_NAMESPACES_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["name"],
        "properties": {
            "name": {"type": "string"},
            "cost_center": {"type": "string"},
            "cpu_request": {"type": "number", "minimum": 0},
            "ram_request_gb": {"type": "number", "minimum": 0},
            "cpu_used": {"type": "number", "minimum": 0},
            "ram_used_gb": {"type": "number", "minimum": 0},
            "storage_gb": {"type": "number", "minimum": 0},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "allocate_cluster_costs",
        "description": "Allocate shared cluster compute, storage, network, and idle costs across namespaces.",
        "inputSchema": {
            "type": "object",
            "required": ["cluster", "namespaces"],
            "properties": {
                "cluster": _CLUSTER_SCHEMA,
                "namespaces": _NAMESPACES_SCHEMA,
                "idle_mode": {"type": "string", "enum": list(IDLE_MODES), "default": "proportional"},
                "usage_blend_weight": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "analyze_idle_and_slack",
        "description": "Quantify unallocated cluster idle cost and per-namespace resource slack waste.",
        "inputSchema": {
            "type": "object",
            "required": ["cluster", "namespaces"],
            "properties": {
                "cluster": _CLUSTER_SCHEMA,
                "namespaces": _NAMESPACES_SCHEMA,
            },
        },
    },
    {
        "name": "compare_attribution_modes",
        "description": "Compare namespace chargeback totals across proportional, unallocated_pool, and equal_split modes.",
        "inputSchema": {
            "type": "object",
            "required": ["cluster", "namespaces"],
            "properties": {
                "cluster": _CLUSTER_SCHEMA,
                "namespaces": _NAMESPACES_SCHEMA,
                "usage_blend_weight": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "aggregate_by_cost_center",
        "description": "Roll up allocated namespace costs into owning cost centers.",
        "inputSchema": {
            "type": "object",
            "required": ["cluster", "namespaces"],
            "properties": {
                "cluster": _CLUSTER_SCHEMA,
                "namespaces": _NAMESPACES_SCHEMA,
                "idle_mode": {"type": "string", "enum": list(IDLE_MODES), "default": "proportional"},
                "usage_blend_weight": {"type": "number", "default": 0.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cluster cost splitter functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "allocate_cluster_costs":
        return allocate_cluster_costs(**args)
    if name == "analyze_idle_and_slack":
        return analyze_idle_and_slack(**args)
    if name == "compare_attribution_modes":
        return compare_attribution_modes(**args)
    if name == "aggregate_by_cost_center":
        return aggregate_by_cost_center(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Shared Kubernetes/Cluster Cost Splitter")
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
