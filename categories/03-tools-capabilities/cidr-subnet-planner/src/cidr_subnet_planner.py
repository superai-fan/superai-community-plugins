"""Pure-stdlib IPv4/IPv6 CIDR subnetting, aggregation, overlap, and VLSM planner."""

from __future__ import annotations

import argparse
import ipaddress
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cidr-subnet-planner"

IPNet = ipaddress.IPv4Network | ipaddress.IPv6Network
IPAddr = ipaddress.IPv4Address | ipaddress.IPv6Address

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_cidr",
        "description": "Inspect an IPv4/IPv6 CIDR block for masks, host range, counts, and scope flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cidr": {"type": "string"},
                "strict": {"type": "boolean"},
            },
            "required": ["cidr"],
        },
    },
    {
        "name": "split_subnet",
        "description": "Split a CIDR block into equal subnets by new_prefix or count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cidr": {"type": "string"},
                "new_prefix": {"type": "integer"},
                "count": {"type": "integer"},
                "max_results": {"type": "integer"},
            },
            "required": ["cidr"],
        },
    },
    {
        "name": "summarize_cidrs",
        "description": "Collapse and summarize contiguous IPv4 or IPv6 CIDR blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cidrs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["cidrs"],
        },
    },
    {
        "name": "check_overlaps",
        "description": "Detect overlaps/containment across CIDR blocks and optional address membership.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cidrs": {"type": "array", "items": {"type": "string"}},
                "addresses": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["cidrs"],
        },
    },
    {
        "name": "plan_vlsm",
        "description": "Allocate named variable-length subnets (by usable hosts) inside a parent CIDR block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_cidr": {"type": "string"},
                "requests": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "hosts": {"type": "integer"},
                        },
                        "required": ["name", "hosts"],
                    },
                },
            },
            "required": ["parent_cidr", "requests"],
        },
    },
]


def _parse_network(cidr: str, strict: bool = False) -> IPNet:
    if not isinstance(cidr, str) or not cidr.strip():
        raise ValueError("cidr must be a non-empty string")
    try:
        return ipaddress.ip_network(cidr.strip(), strict=strict)
    except ValueError as exc:
        raise ValueError(f"Invalid CIDR {cidr!r}: {exc}") from exc


def _parse_address(addr: str) -> IPAddr:
    if not isinstance(addr, str) or not addr.strip():
        raise ValueError("address must be a non-empty string")
    try:
        return ipaddress.ip_address(addr.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid IP address {addr!r}: {exc}") from exc


def _usable_host_info(net: IPNet) -> tuple[int, str, str]:
    total = int(net.num_addresses)
    if net.version == 4:
        if net.prefixlen == 32:
            return 1, str(net.network_address), str(net.network_address)
        if net.prefixlen == 31:
            return 2, str(net.network_address), str(net.broadcast_address)
        first = str(ipaddress.IPv4Address(int(net.network_address) + 1))
        last = str(ipaddress.IPv4Address(int(net.broadcast_address) - 1))
        return max(0, total - 2), first, last
    # IPv6: all addresses in prefix are generally usable (no broadcast)
    first = str(net.network_address)
    last = str(net.broadcast_address)
    return total, first, last


def _network_summary(net: IPNet) -> dict[str, Any]:
    usable_count, first_host, last_host = _usable_host_info(net)
    return {
        "cidr": str(net),
        "version": net.version,
        "network_address": str(net.network_address),
        "broadcast_address": str(net.broadcast_address) if net.version == 4 else None,
        "netmask": str(net.netmask),
        "hostmask": str(net.hostmask),
        "prefix_length": net.prefixlen,
        "total_addresses": str(net.num_addresses) if net.version == 6 and net.num_addresses > 10**15 else int(net.num_addresses),
        "usable_hosts": str(usable_count) if net.version == 6 and usable_count > 10**15 else usable_count,
        "first_usable": first_host,
        "last_usable": last_host,
        "is_private": net.is_private,
        "is_global": net.is_global,
        "is_loopback": net.is_loopback,
        "is_link_local": net.is_link_local,
        "is_multicast": net.is_multicast,
    }


def inspect_cidr(cidr: str, strict: bool = False) -> dict[str, Any]:
    """Return detailed metadata for an IPv4 or IPv6 CIDR block."""
    net = _parse_network(cidr, strict=strict)
    return _network_summary(net)


def split_subnet(
    cidr: str,
    new_prefix: int | None = None,
    count: int | None = None,
    max_results: int = 256,
) -> dict[str, Any]:
    """Split a parent CIDR into equal child subnets by new_prefix or count."""
    net = _parse_network(cidr, strict=False)
    if max_results < 1 or max_results > 1024:
        raise ValueError("max_results must be between 1 and 1024")
    if new_prefix is None and count is None:
        raise ValueError("Provide either 'new_prefix' or 'count'")
    if new_prefix is not None and count is not None:
        raise ValueError("Provide only one of 'new_prefix' or 'count'")

    if count is not None:
        if count < 1:
            raise ValueError("count must be >= 1")
        bits = math.ceil(math.log2(count)) if count > 1 else 0
        target_prefix = net.prefixlen + bits
    else:
        target_prefix = int(new_prefix)  # type: ignore[arg-type]

    if target_prefix < net.prefixlen or target_prefix > net.max_prefixlen:
        raise ValueError(
            f"target prefix /{target_prefix} out of valid range [/{net.prefixlen}, /{net.max_prefixlen}]"
        )

    total_children = 1 << (target_prefix - net.prefixlen)
    children: list[dict[str, Any]] = []
    for idx, sub in enumerate(net.subnets(new_prefix=target_prefix)):
        if idx >= max_results:
            break
        usable, first_h, last_h = _usable_host_info(sub)
        children.append({
            "cidr": str(sub),
            "first_usable": first_h,
            "last_usable": last_h,
            "usable_hosts": str(usable) if sub.version == 6 and usable > 10**15 else usable,
        })

    return {
        "parent_cidr": str(net),
        "new_prefix": target_prefix,
        "total_subnets": total_children,
        "returned_count": len(children),
        "truncated": total_children > len(children),
        "subnets": children,
    }


def summarize_cidrs(cidrs: list[str]) -> dict[str, Any]:
    """Collapse contiguous CIDR blocks separately for IPv4 and IPv6."""
    if not isinstance(cidrs, list) or not cidrs:
        raise ValueError("cidrs must be a non-empty list of CIDR strings")
    v4_nets: list[ipaddress.IPv4Network] = []
    v6_nets: list[ipaddress.IPv6Network] = []
    for raw in cidrs:
        net = _parse_network(str(raw), strict=False)
        if isinstance(net, ipaddress.IPv4Network):
            v4_nets.append(net)
        else:
            v6_nets.append(net)

    v4_sum = [str(n) for n in ipaddress.collapse_addresses(v4_nets)] if v4_nets else []
    v6_sum = [str(n) for n in ipaddress.collapse_addresses(v6_nets)] if v6_nets else []
    combined = v4_sum + v6_sum
    return {
        "input_count": len(cidrs),
        "summarized_count": len(combined),
        "reduction_count": len(cidrs) - len(combined),
        "ipv4": v4_sum,
        "ipv6": v6_sum,
        "summarized": combined,
    }


def check_overlaps(cidrs: list[str], addresses: list[str] | None = None) -> dict[str, Any]:
    """Detect pairwise overlaps/containment across CIDR blocks and optional IP membership."""
    if not isinstance(cidrs, list) or not cidrs:
        raise ValueError("cidrs must be a non-empty list")
    parsed = [(str(raw), _parse_network(str(raw), strict=False)) for raw in cidrs]
    overlaps: list[dict[str, str]] = []

    for i in range(len(parsed)):
        raw_a, net_a = parsed[i]
        for j in range(i + 1, len(parsed)):
            raw_b, net_b = parsed[j]
            if net_a.version != net_b.version:
                continue
            if net_a.overlaps(net_b):
                if net_a == net_b:
                    rel = "duplicate"
                elif net_b.subnet_of(net_a):  # type: ignore[arg-type]
                    rel = "contains"
                elif net_a.subnet_of(net_b):  # type: ignore[arg-type]
                    rel = "contained_by"
                else:
                    rel = "overlaps"
                overlaps.append({"a": raw_a, "b": raw_b, "relation": rel})

    membership: list[dict[str, Any]] = []
    if addresses:
        for raw_ip in addresses:
            addr = _parse_address(str(raw_ip))
            matches = [raw for raw, net in parsed if net.version == addr.version and addr in net]
            membership.append({"address": raw_ip, "matched_cidrs": matches, "covered": len(matches) > 0})

    return {
        "cidr_count": len(parsed),
        "has_overlaps": len(overlaps) > 0,
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
        "membership": membership,
    }


def _required_prefix_for_hosts(version: int, max_prefix: int, hosts: int) -> int:
    if hosts < 1:
        raise ValueError("Requested hosts must be >= 1")
    if version == 4:
        if hosts == 1:
            return 32
        if hosts == 2:
            return 31
        needed = hosts + 2
        bits = math.ceil(math.log2(needed))
        prefix = 32 - bits
    else:
        bits = math.ceil(math.log2(hosts)) if hosts > 1 else 0
        prefix = max_prefix - bits
    if prefix < 0:
        raise ValueError(f"Host count {hosts} exceeds address space")
    return prefix


def plan_vlsm(parent_cidr: str, requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Allocate variable-length subnets largest-first within parent_cidr."""
    parent = _parse_network(parent_cidr, strict=False)
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests must be a non-empty list of {name, hosts} objects")

    normalized_reqs: list[dict[str, Any]] = []
    for req in requests:
        if not isinstance(req, dict) or "name" not in req or "hosts" not in req:
            raise ValueError("Each request must include 'name' and 'hosts'")
        hosts = int(req["hosts"])
        prefix = _required_prefix_for_hosts(parent.version, parent.max_prefixlen, hosts)
        if prefix < parent.prefixlen:
            raise ValueError(f"Request {req['name']!r} ({hosts} hosts, /{prefix}) does not fit in {parent}")
        normalized_reqs.append({"name": str(req["name"]), "hosts": hosts, "prefix": prefix})

    # Largest block first (smallest prefix length)
    normalized_reqs.sort(key=lambda r: (r["prefix"], -r["hosts"], r["name"]))
    free_blocks: list[IPNet] = [parent]
    allocations: list[dict[str, Any]] = []
    unallocated: list[dict[str, Any]] = []
    allocated_total = 0

    for req in normalized_reqs:
        req_prefix = req["prefix"]
        # Pick smallest available block that fits req_prefix
        candidates = [(idx, blk) for idx, blk in enumerate(free_blocks) if blk.prefixlen <= req_prefix]
        if not candidates:
            unallocated.append({"name": req["name"], "hosts": req["hosts"], "reason": "insufficient_contiguous_space"})
            continue
        candidates.sort(key=lambda pair: (-pair[1].prefixlen, int(pair[1].network_address)))
        chosen_idx, chosen_blk = candidates[0]
        free_blocks.pop(chosen_idx)

        allocated = next(chosen_blk.subnets(new_prefix=req_prefix))
        leftovers = list(chosen_blk.address_exclude(allocated))  # type: ignore[arg-type]
        free_blocks.extend(leftovers)
        free_blocks.sort(key=lambda b: int(b.network_address))

        usable, first_h, last_h = _usable_host_info(allocated)
        allocated_total += int(allocated.num_addresses)
        allocations.append({
            "name": req["name"],
            "requested_hosts": req["hosts"],
            "cidr": str(allocated),
            "usable_hosts": str(usable) if parent.version == 6 and usable > 10**15 else usable,
            "first_usable": first_h,
            "last_usable": last_h,
            "efficiency": round(req["hosts"] / usable, 4) if usable else 0.0,
        })

    collapsed_free = [str(b) for b in ipaddress.collapse_addresses(free_blocks)] if free_blocks else []
    parent_total = int(parent.num_addresses)
    utilization = round(allocated_total / parent_total, 4) if parent_total else 0.0
    return {
        "parent_cidr": str(parent),
        "allocated_count": len(allocations),
        "unallocated_count": len(unallocated),
        "utilization": utilization,
        "allocations": allocations,
        "unallocated": unallocated,
        "remaining_blocks": collapsed_free,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "inspect_cidr":
            res = inspect_cidr(cidr=args["cidr"], strict=bool(args.get("strict", False)))
        elif tool_name == "split_subnet":
            res = split_subnet(
                cidr=args["cidr"],
                new_prefix=args.get("new_prefix"),
                count=args.get("count"),
                max_results=int(args.get("max_results", 256)),
            )
        elif tool_name == "summarize_cidrs":
            res = summarize_cidrs(cidrs=args["cidrs"])
        elif tool_name == "check_overlaps":
            res = check_overlaps(cidrs=args["cidrs"], addresses=args.get("addresses"))
        elif tool_name == "plan_vlsm":
            res = plan_vlsm(parent_cidr=args["parent_cidr"], requests=args["requests"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="IPv4/IPv6 CIDR & VLSM planner")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
