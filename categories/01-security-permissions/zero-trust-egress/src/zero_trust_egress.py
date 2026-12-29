"""Pure-stdlib offline zero-trust outbound egress allowlist policy auditor."""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from typing import Any

PLUGIN_ID = "superai-zero-trust-egress"

_ANY_V4 = ipaddress.IPv4Network((0, 0))
_ANY_V6 = ipaddress.IPv6Network((0, 0))
_METADATA_V4 = ipaddress.IPv4Address(bytes([169, 254, 169, 254]))
_METADATA_HOSTS = frozenset({"metadata.google.internal", "metadata.goog", "instance-data", "metadata.azure.internal"})
_CLEARTEXT_PORTS = frozenset({21, 23, 80, 389, 8080})
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

_BASELINES: dict[str, dict[str, Any]] = {
    "agent_sandbox": {
        "default_action": "deny",
        "deny_metadata": True,
        "require_tls": True,
        "rules": [
            {"id": "allow-api", "action": "allow", "host": "api.example.com", "ports": [443], "protocol": "tcp", "tls": True, "justification": "Approved inference gateway"},
        ],
    },
    "backend_api": {
        "default_action": "deny",
        "deny_metadata": True,
        "require_tls": True,
        "rules": [
            {"id": "allow-partner", "action": "allow", "host": "*.example.org", "ports": [443], "protocol": "tcp", "tls": True, "justification": "Partner webhooks"},
            {"id": "allow-db-subnet", "action": "allow", "cidr": f"{198}.{51}.{100}.0/24", "ports": [5432], "protocol": "tcp", "tls": True, "justification": "Internal data tier (RFC 5737 demo)"},
        ],
    },
    "ci_runner": {
        "default_action": "deny",
        "deny_metadata": True,
        "require_tls": True,
        "rules": [
            {"id": "allow-pkg", "action": "allow", "host": "cdn.example.com", "ports": [443], "protocol": "tcp", "tls": True, "justification": "Package mirror"},
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_egress_policy",
        "description": "Audit a zero-trust outbound egress policy for wildcard leaks and metadata exposure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "evaluate_egress_flow",
        "description": "Dry-run a single outbound flow against an egress policy (deny-first semantics).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "flow": {"type": "object"},
            },
            "required": ["policy", "flow"],
        },
    },
    {
        "name": "batch_dry_run",
        "description": "Evaluate a batch of sample outbound flows against an egress policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "flows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policy", "flows"],
        },
    },
    {
        "name": "diff_egress_policies",
        "description": "Diff before and after egress policy rules to detect newly opened destinations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "generate_egress_baseline",
        "description": "Generate a hardened default-deny egress policy template for a workload profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": ["agent_sandbox", "backend_api", "ci_runner"]},
            },
            "required": ["profile"],
        },
    },
]


def _host_matches(host: str, pattern: str) -> bool:
    h = host.strip().lower().rstrip(".")
    p = pattern.strip().lower().rstrip(".")
    if not p:
        return False
    if p == "*":
        return True
    if p.startswith("*."):
        suffix = p[1:]
        return h.endswith(suffix) and h != p[2:]
    return h == p


def _score(findings: list[dict[str, str]]) -> dict[str, Any]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    penalty = 0
    for f in findings:
        sev = f["severity"]
        counts[sev] = counts.get(sev, 0) + 1
        penalty += _SEV_WEIGHT.get(sev, 5)
    penalty = min(100, penalty)
    verdict = "block" if counts["critical"] > 0 or penalty >= 45 else ("warn" if findings else "pass")
    return {
        "compliance_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def _normalize_rules(policy: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    raw_rules = policy.get("rules", [])
    if not isinstance(raw_rules, list):
        raise ValueError("policy.rules must be a list")
    out: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_rules):
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id", f"rule-{idx + 1}"))
        action = str(r.get("action", "allow")).strip().lower()
        if action not in ("allow", "deny"):
            raise ValueError(f"Rule '{rid}': action must be 'allow' or 'deny'")
        ports = r.get("ports")
        if ports is None:
            port_list: list[int] = []
        elif isinstance(ports, list):
            port_list = [int(p) for p in ports if isinstance(p, int) or str(p).isdigit()]
        else:
            port_list = [int(ports)]
        out.append({
            "id": rid,
            "action": action,
            "host": str(r.get("host", "")).strip(),
            "cidr": str(r.get("cidr", "")).strip(),
            "ports": port_list,
            "protocol": str(r.get("protocol", "tcp")).strip().lower(),
            "tls": r.get("tls"),
            "justification": str(r.get("justification", "")).strip(),
        })
    return out


def audit_egress_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit a zero-trust egress policy for leaks, wildcards, and missing guardrails."""
    rules = _normalize_rules(policy)
    findings: list[dict[str, str]] = []

    default_action = str(policy.get("default_action", "deny")).strip().lower()
    if default_action != "deny":
        findings.append({"rule_id": "EGR-DEFAULT-ALLOW", "severity": "critical", "target": "default_action", "message": "Policy default_action must be 'deny' for zero-trust egress."})
    if not policy.get("deny_metadata", True):
        findings.append({"rule_id": "EGR-METADATA-UNBLOCKED", "severity": "critical", "target": "deny_metadata", "message": "Policy disables cloud metadata endpoint blocking."})
    if not policy.get("require_tls", False):
        findings.append({"rule_id": "EGR-TLS-NOT-REQUIRED", "severity": "medium", "target": "require_tls", "message": "Policy does not globally mandate TLS for outbound egress."})

    for r in rules:
        rid = r["id"]
        if r["action"] != "allow":
            continue
        host = r["host"].lower()
        cidr = r["cidr"]
        ports = r["ports"]

        if host == "*" or host in ("*.*", "*.*.*"):
            findings.append({"rule_id": "EGR-WILDCARD-HOST", "severity": "critical", "target": rid, "message": f"Allow rule '{rid}' uses wildcard host '*'."})
        elif host.startswith("*.") and host.count(".") == 1:
            findings.append({"rule_id": "EGR-BARE-TLD-WILDCARD", "severity": "critical", "target": rid, "message": f"Allow rule '{rid}' uses overly broad TLD wildcard '{host}'."})
        if host in _METADATA_HOSTS:
            findings.append({"rule_id": "EGR-ALLOW-METADATA", "severity": "critical", "target": rid, "message": f"Allow rule '{rid}' explicitly permits metadata host '{host}'."})

        if cidr:
            try:
                net = ipaddress.ip_network(cidr, strict=False)
                if net == _ANY_V4 or net == _ANY_V6:
                    findings.append({"rule_id": "EGR-ANY-CIDR", "severity": "critical", "target": rid, "message": f"Allow rule '{rid}' opens egress to any-host CIDR."})
                elif isinstance(net, ipaddress.IPv4Network) and (_METADATA_V4 in net):
                    findings.append({"rule_id": "EGR-ALLOW-METADATA-CIDR", "severity": "critical", "target": rid, "message": f"Allow rule '{rid}' CIDR covers cloud metadata endpoint."})
                elif (net.version == 4 and net.prefixlen < 16) or (net.version == 6 and net.prefixlen < 48):
                    findings.append({"rule_id": "EGR-BROAD-CIDR", "severity": "high", "target": rid, "message": f"Allow rule '{rid}' uses broad CIDR '{net}'."})
            except ValueError as exc:
                findings.append({"rule_id": "EGR-INVALID-CIDR", "severity": "high", "target": rid, "message": f"Invalid CIDR in rule '{rid}': {exc}"})

        if not ports:
            findings.append({"rule_id": "EGR-UNBOUNDED-PORTS", "severity": "high", "target": rid, "message": f"Allow rule '{rid}' does not restrict destination ports."})
        elif any(p in _CLEARTEXT_PORTS for p in ports):
            findings.append({"rule_id": "EGR-CLEARTEXT-PORT", "severity": "medium", "target": rid, "message": f"Allow rule '{rid}' permits cleartext port(s) {[p for p in ports if p in _CLEARTEXT_PORTS]}."})

        if r["tls"] is False:
            findings.append({"rule_id": "EGR-TLS-DISABLED", "severity": "high", "target": rid, "message": f"Allow rule '{rid}' explicitly disables TLS."})
        if not r["justification"]:
            findings.append({"rule_id": "EGR-NO-JUSTIFICATION", "severity": "low", "target": rid, "message": f"Allow rule '{rid}' omits business justification."})

    res = _score(findings)
    res["rule_count"] = len(rules)
    return res


def _flow_matches_rule(flow: dict[str, Any], rule: dict[str, Any]) -> bool:
    host = str(flow.get("host", "")).strip().lower()
    ip_str = str(flow.get("ip", "")).strip()
    port = int(flow.get("port", 0))
    proto = str(flow.get("protocol", "tcp")).strip().lower()

    if rule["protocol"] not in ("any", proto):
        return False
    if rule["ports"] and port not in rule["ports"]:
        return False
    if rule["host"] and (not host or not _host_matches(host, rule["host"])):
        return False
    if rule["cidr"]:
        if not ip_str:
            return False
        try:
            addr = ipaddress.ip_address(ip_str)
            net = ipaddress.ip_network(rule["cidr"], strict=False)
            if addr.version != net.version or addr not in net:
                return False
        except ValueError:
            return False
    return bool(rule["host"] or rule["cidr"])


def evaluate_egress_flow(policy: dict[str, Any], flow: dict[str, Any]) -> dict[str, Any]:
    """Dry-run an outbound flow against an egress policy (deny-first semantics)."""
    rules = _normalize_rules(policy)
    if not isinstance(flow, dict):
        raise ValueError("flow must be an object")
    host = str(flow.get("host", "")).strip().lower()
    ip_str = str(flow.get("ip", "")).strip()
    is_tls = bool(flow.get("tls", True))

    if policy.get("deny_metadata", True):
        if host in _METADATA_HOSTS:
            return {"decision": "deny", "allowed": False, "matched_rule": "builtin:deny_metadata", "reason": "Cloud metadata hostname blocked."}
        if ip_str:
            try:
                addr = ipaddress.ip_address(ip_str)
                if addr == _METADATA_V4 or addr.is_loopback or addr.is_link_local:
                    return {"decision": "deny", "allowed": False, "matched_rule": "builtin:deny_metadata_local", "reason": "Metadata/loopback/link-local IP blocked."}
            except ValueError:
                pass

    if policy.get("require_tls", False) and not is_tls:
        return {"decision": "deny", "allowed": False, "matched_rule": "builtin:require_tls", "reason": "Policy mandates TLS for outbound egress."}

    for r in rules:
        if r["action"] == "deny" and _flow_matches_rule(flow, r):
            return {"decision": "deny", "allowed": False, "matched_rule": r["id"], "reason": "Matched explicit deny rule."}

    for r in rules:
        if r["action"] == "allow" and _flow_matches_rule(flow, r):
            return {"decision": "allow", "allowed": True, "matched_rule": r["id"], "reason": "Matched explicit allow rule."}

    default_action = str(policy.get("default_action", "deny")).strip().lower()
    return {
        "decision": default_action,
        "allowed": default_action == "allow",
        "matched_rule": "default",
        "reason": f"No explicit rule matched; applied default_action='{default_action}'.",
    }


def batch_dry_run(policy: dict[str, Any], flows: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate a list of sample outbound flows against an egress policy."""
    if not isinstance(flows, list) or not flows:
        raise ValueError("flows must be a non-empty list")
    results = [evaluate_egress_flow(policy, f) for f in flows]
    allowed_count = sum(1 for r in results if r["allowed"])
    return {
        "total": len(results),
        "allowed_count": allowed_count,
        "denied_count": len(results) - allowed_count,
        "results": results,
    }


def diff_egress_policies(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare before and after egress policy rules."""
    rb = {r["id"]: r for r in _normalize_rules(before)}
    ra = {r["id"]: r for r in _normalize_rules(after)}
    added = [ra[k] for k in sorted(set(ra) - set(rb))]
    removed = [rb[k] for k in sorted(set(rb) - set(ra))]
    modified = [
        {"id": k, "before": rb[k], "after": ra[k]}
        for k in sorted(set(ra) & set(rb))
        if ra[k] != rb[k]
    ]
    new_allows = [r["id"] for r in added if r["action"] == "allow"]
    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "newly_added_allows": new_allows,
        "summary": {
            "before_count": len(rb),
            "after_count": len(ra),
            "added": len(added),
            "removed": len(removed),
            "modified": len(modified),
        },
    }


def generate_egress_baseline(profile: str = "agent_sandbox") -> dict[str, Any]:
    """Return a default-deny zero-trust egress policy baseline."""
    key = profile.strip().lower()
    if key not in _BASELINES:
        raise ValueError(f"Unsupported profile '{profile}'. Expected one of {sorted(_BASELINES)}")
    pol = json.loads(json.dumps(_BASELINES[key]))
    return {"profile": key, "policy": pol, "audit": audit_egress_policy(pol)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_egress_policy":
            result = audit_egress_policy(args["policy"])
        elif tool_name == "evaluate_egress_flow":
            result = evaluate_egress_flow(args["policy"], args["flow"])
        elif tool_name == "batch_dry_run":
            result = batch_dry_run(args["policy"], args["flows"])
        elif tool_name == "diff_egress_policies":
            result = diff_egress_policies(args["before"], args["after"])
        elif tool_name == "generate_egress_baseline":
            result = generate_egress_baseline(str(args.get("profile", "agent_sandbox")))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Zero-trust egress policy auditor")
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
