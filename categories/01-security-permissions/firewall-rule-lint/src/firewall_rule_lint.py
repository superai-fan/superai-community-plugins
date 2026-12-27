"""Pure-stdlib offline cloud security-group and firewall rule conflict auditor."""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from typing import Any

PLUGIN_ID = "superai-firewall-rule-lint"

_ANY_V4 = ipaddress.IPv4Network((0, 0))
_ANY_V6 = ipaddress.IPv6Network((0, 0))
_SENSITIVE_PORTS = {22, 23, 3389, 5432, 3306, 6379, 9200, 27017, 2375, 2376}
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_firewall_rules",
        "description": "Audit firewall/security-group rules for exposure, shadowing, and hygiene issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "detect_shadowed_rules",
        "description": "Identify shadowed, redundant, and conflicting rule pairs in priority order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "simulate_packet",
        "description": "Simulate first-match firewall evaluation for a packet against ordered rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
                "packet": {"type": "object"},
                "default_action": {"type": "string", "enum": ["deny", "allow"]},
            },
            "required": ["rules", "packet"],
        },
    },
    {
        "name": "diff_rule_sets",
        "description": "Diff two firewall rule sets for added, removed, and modified entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "array", "items": {"type": "object"}},
                "after": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "suggest_least_privilege",
        "description": "Generate least-privilege tightening recommendations for broad rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
]


def _normalize_rule(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"Rule at index {idx} must be an object")
    rid = str(raw.get("id", f"rule-{idx + 1}"))
    priority = int(raw.get("priority", (idx + 1) * 100))
    direction = str(raw.get("direction", "ingress")).strip().lower()
    if direction not in ("ingress", "egress"):
        raise ValueError(f"Rule '{rid}': direction must be 'ingress' or 'egress'")
    action = str(raw.get("action", "allow")).strip().lower()
    if action not in ("allow", "deny"):
        raise ValueError(f"Rule '{rid}': action must be 'allow' or 'deny'")
    protocol = str(raw.get("protocol", "any")).strip().lower()
    if protocol not in ("tcp", "udp", "icmp", "any", "-1"):
        raise ValueError(f"Rule '{rid}': unsupported protocol '{protocol}'")
    if protocol == "-1":
        protocol = "any"

    cidr_str = str(raw.get("cidr", "")).strip()
    if not cidr_str:
        raise ValueError(f"Rule '{rid}': missing 'cidr'")
    try:
        net = ipaddress.ip_network(cidr_str, strict=False)
    except ValueError as exc:
        raise ValueError(f"Rule '{rid}': invalid CIDR '{cidr_str}': {exc}") from exc

    if protocol in ("any", "icmp") and raw.get("port_from") is None and raw.get("port_to") is None:
        p_from, p_to = 0, 65535
    else:
        p_from = int(raw.get("port_from", raw.get("port", 0)))
        p_to = int(raw.get("port_to", raw.get("port", 65535 if raw.get("port_from") is None else p_from)))
    if not (0 <= p_from <= p_to <= 65535):
        raise ValueError(f"Rule '{rid}': invalid port range {p_from}-{p_to}")

    return {
        "id": rid,
        "priority": priority,
        "direction": direction,
        "action": action,
        "protocol": protocol,
        "cidr": str(net),
        "network": net,
        "port_from": p_from,
        "port_to": p_to,
        "description": str(raw.get("description", "")).strip(),
    }


def _net_covers(outer: ipaddress.IPv4Network | ipaddress.IPv6Network, inner: ipaddress.IPv4Network | ipaddress.IPv6Network) -> bool:
    if outer.version != inner.version:
        return False
    return inner.subnet_of(outer)


def _proto_covers(outer: str, inner: str) -> bool:
    return outer == "any" or outer == inner


def _rule_covers(first: dict[str, Any], second: dict[str, Any]) -> bool:
    return (
        first["direction"] == second["direction"]
        and _proto_covers(first["protocol"], second["protocol"])
        and _net_covers(first["network"], second["network"])
        and first["port_from"] <= second["port_from"]
        and first["port_to"] >= second["port_to"]
    )


def _is_world_cidr(net: ipaddress.IPv4Network | ipaddress.IPv6Network) -> bool:
    return net == _ANY_V4 or net == _ANY_V6


def _serialize_rule(r: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in r.items() if k != "network"}


def detect_shadowed_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect shadowed, redundant, and conflicting rule pairs in priority order."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")
    norm = sorted((_normalize_rule(r, i) for i, r in enumerate(rules)), key=lambda x: (x["priority"], x["id"]))
    shadowed: list[dict[str, Any]] = []
    redundant: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for i in range(len(norm)):
        earlier = norm[i]
        for j in range(i + 1, len(norm)):
            later = norm[j]
            if _rule_covers(earlier, later):
                pair = {
                    "earlier_id": earlier["id"],
                    "earlier_priority": earlier["priority"],
                    "later_id": later["id"],
                    "later_priority": later["priority"],
                    "earlier_action": earlier["action"],
                    "later_action": later["action"],
                }
                if earlier["action"] == later["action"]:
                    redundant.append({**pair, "reason": "Later rule is completely covered by an earlier rule with the same action."})
                else:
                    shadowed.append({**pair, "reason": "Later rule is completely shadowed by an earlier rule with the opposite action."})
                    conflicts.append(pair)

    return {
        "rule_count": len(norm),
        "shadowed_count": len(shadowed),
        "redundant_count": len(redundant),
        "shadowed": shadowed,
        "redundant": redundant,
        "conflicts": conflicts,
    }


def lint_firewall_rules(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit firewall rules for broad exposure, shadowing, and hygiene issues."""
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")
    norm = sorted((_normalize_rule(r, i) for i, i_r in enumerate(rules) for r in [i_r]), key=lambda x: (x["priority"], x["id"]))
    findings: list[dict[str, Any]] = []

    for r in norm:
        net = r["network"]
        world = _is_world_cidr(net)
        port_span = r["port_to"] - r["port_from"]
        if r["action"] == "allow" and r["direction"] == "ingress" and world:
            if r["protocol"] == "any" or (r["port_from"] == 0 and r["port_to"] == 65535):
                findings.append({"rule_id": "FW-ANY-ANY-INGRESS", "severity": "critical", "target": r["id"], "message": f"Rule '{r['id']}' allows unrestricted ingress on all ports/protocols."})
            else:
                exposed = sorted(p for p in _SENSITIVE_PORTS if r["port_from"] <= p <= r["port_to"])
                if exposed:
                    findings.append({"rule_id": "FW-PUBLIC-SENSITIVE-PORT", "severity": "critical", "target": r["id"], "message": f"Rule '{r['id']}' exposes sensitive port(s) {exposed} publicly."})
                elif port_span > 1000:
                    findings.append({"rule_id": "FW-WIDE-PUBLIC-RANGE", "severity": "high", "target": r["id"], "message": f"Rule '{r['id']}' opens wide public port range {r['port_from']}-{r['port_to']}."})
        elif r["action"] == "allow" and port_span > 10000:
            findings.append({"rule_id": "FW-WIDE-PORT-RANGE", "severity": "medium", "target": r["id"], "message": f"Rule '{r['id']}' allows overly wide port range {r['port_from']}-{r['port_to']}."})

        if not r["description"]:
            findings.append({"rule_id": "FW-MISSING-DESCRIPTION", "severity": "low", "target": r["id"], "message": f"Rule '{r['id']}' is missing a description."})

    shadow_report = detect_shadowed_rules(rules)
    for sh in shadow_report["shadowed"]:
        findings.append({"rule_id": "FW-SHADOWED-CONFLICT", "severity": "high", "target": sh["later_id"], "message": f"Rule '{sh['later_id']}' is shadowed by '{sh['earlier_id']}' ({sh['earlier_action']} vs {sh['later_action']})."})
    for rd in shadow_report["redundant"]:
        findings.append({"rule_id": "FW-REDUNDANT-RULE", "severity": "low", "target": rd["later_id"], "message": f"Rule '{rd['later_id']}' is redundant under '{rd['earlier_id']}'."})

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) or penalty >= 45 else (
        "warn" if findings else "pass"
    )
    return {
        "rule_count": len(norm),
        "risk_score": penalty,
        "security_score": max(0, 100 - penalty),
        "verdict": verdict,
        "shadow_summary": {
            "shadowed": shadow_report["shadowed_count"],
            "redundant": shadow_report["redundant_count"],
        },
        "findings": findings,
    }


def simulate_packet(
    rules: list[dict[str, Any]],
    packet: dict[str, Any],
    default_action: str = "deny",
) -> dict[str, Any]:
    """Simulate first-match firewall evaluation for a single packet."""
    if not isinstance(packet, dict):
        raise ValueError("packet must be an object")
    ip_str = str(packet.get("ip") or packet.get("src_ip") or "").strip()
    if not ip_str:
        raise ValueError("packet requires 'ip' or 'src_ip'")
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError as exc:
        raise ValueError(f"Invalid packet IP '{ip_str}': {exc}") from exc
    dst_port = int(packet.get("dst_port", packet.get("port", 0)))
    protocol = str(packet.get("protocol", "tcp")).strip().lower()
    direction = str(packet.get("direction", "ingress")).strip().lower()
    if default_action not in ("allow", "deny"):
        raise ValueError("default_action must be 'allow' or 'deny'")

    norm = sorted((_normalize_rule(r, i) for i, r in enumerate(rules)), key=lambda x: (x["priority"], x["id"]))
    trace: list[dict[str, Any]] = []
    for r in norm:
        matched = (
            r["direction"] == direction
            and _proto_covers(r["protocol"], protocol)
            and addr.version == r["network"].version
            and (addr in r["network"])
            and r["port_from"] <= dst_port <= r["port_to"]
        )
        trace.append({"rule_id": r["id"], "priority": r["priority"], "matched": matched})
        if matched:
            return {
                "action": r["action"],
                "matched_rule_id": r["id"],
                "matched_priority": r["priority"],
                "default_applied": False,
                "trace": trace,
            }
    return {
        "action": default_action,
        "matched_rule_id": None,
        "matched_priority": None,
        "default_applied": True,
        "trace": trace,
    }


def diff_rule_sets(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare before/after firewall rule sets by rule ID."""
    map_b = {r["id"]: _serialize_rule(r) for r in (_normalize_rule(x, i) for i, x in enumerate(before))}
    map_a = {r["id"]: _serialize_rule(r) for r in (_normalize_rule(x, i) for i, x in enumerate(after))}
    added = [map_a[k] for k in sorted(set(map_a) - set(map_b))]
    removed = [map_b[k] for k in sorted(set(map_b) - set(map_a))]
    modified: list[dict[str, Any]] = []
    unchanged = 0
    for k in sorted(set(map_a) & set(map_b)):
        if map_a[k] != map_b[k]:
            modified.append({"id": k, "before": map_b[k], "after": map_a[k]})
        else:
            unchanged += 1
    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "unchanged_count": unchanged,
        "summary": {
            "before_total": len(map_b),
            "after_total": len(map_a),
            "added": len(added),
            "removed": len(removed),
            "modified": len(modified),
        },
    }


def suggest_least_privilege(rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Suggest least-privilege tightenings for broad or shadowed rules."""
    lint = lint_firewall_rules(rules)
    recommendations: list[dict[str, str]] = []
    for f in lint["findings"]:
        rid = f["rule_id"]
        if rid == "FW-ANY-ANY-INGRESS":
            recommendations.append({"target": f["target"], "action": "Replace any-any allow rule with explicit TCP/UDP ports and trusted RFC/corporate CIDRs."})
        elif rid == "FW-PUBLIC-SENSITIVE-PORT":
            recommendations.append({"target": f["target"], "action": "Restrict admin/DB ports to bastion/VPN CIDR blocks instead of public access."})
        elif rid in ("FW-WIDE-PUBLIC-RANGE", "FW-WIDE-PORT-RANGE"):
            recommendations.append({"target": f["target"], "action": "Split wide port range into only the specific service ports required."})
        elif rid in ("FW-SHADOWED-CONFLICT", "FW-REDUNDANT-RULE"):
            recommendations.append({"target": f["target"], "action": "Reorder priorities or remove dead shadowed/redundant rule entries."})
    return {"verdict": lint["verdict"], "recommendation_count": len(recommendations), "recommendations": recommendations}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "lint_firewall_rules":
            result = lint_firewall_rules(args["rules"])
        elif tool_name == "detect_shadowed_rules":
            result = detect_shadowed_rules(args["rules"])
        elif tool_name == "simulate_packet":
            result = simulate_packet(args["rules"], args["packet"], default_action=str(args.get("default_action", "deny")))
        elif tool_name == "diff_rule_sets":
            result = diff_rule_sets(args["before"], args["after"])
        elif tool_name == "suggest_least_privilege":
            result = suggest_least_privilege(args["rules"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline firewall rule linter")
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
