"""Offline eBPF/Cilium-style L3/L4/L7 network and syscall policy auditor."""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ebpf-policy-lint"

HIGH_RISK_SYSCALLS = {
    "ptrace", "mount", "umount2", "kexec_load", "init_module", "finit_module",
    "bpf", "perf_event_open", "setns", "unshare", "pivot_root", "reboot",
}

TOOL_SPEC = [
    {
        "name": "audit_network_policies",
        "description": "Audit Cilium-style L3/L4/L7 network policy specs for wildcards and broad exposure.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "simulate_flow_verdict",
        "description": "Dry-run simulate an egress/ingress flow against loaded network policies.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "flow": {"type": "object"},
            },
            "required": ["policies", "flow"],
        },
    },
    {
        "name": "audit_syscall_policy",
        "description": "Audit eBPF syscall allow/deny rules for dangerous container-escape syscalls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rules": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rules"],
        },
    },
    {
        "name": "narrow_policy_from_flows",
        "description": "Synthesize least-privilege L3/L4/L7 allow rules from observed legitimate flows.",
        "input_schema": {
            "type": "object",
            "properties": {
                "flows": {"type": "array", "items": {"type": "object"}},
                "policy_name": {"type": "string"},
            },
            "required": ["flows"],
        },
    },
    {
        "name": "score_policy_bundle",
        "description": "Compute composite 0-100 posture score across network and syscall policies.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "syscall_rules": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _labels_match(selector: dict[str, Any], labels: dict[str, Any]) -> bool:
    if not selector:
        return True
    for k, v in selector.items():
        if str(labels.get(k)) != str(v):
            return False
    return True


def _cidr_matches(cidr: str, ip_str: str) -> bool:
    try:
        net = ipaddress.ip_network(cidr, strict=False)
        addr = ipaddress.ip_address(ip_str)
        return addr in net
    except ValueError:
        return False


def audit_network_policies(args: dict[str, Any]) -> dict[str, Any]:
    policies = args.get("policies")
    if not isinstance(policies, list):
        raise ValueError("'policies' must be a list of objects.")

    findings: list[dict[str, Any]] = []
    for idx, pol in enumerate(policies):
        if not isinstance(pol, dict):
            continue
        name = str(pol.get("name") or f"policy-{idx + 1}")
        sel = pol.get("endpoint_selector")
        if isinstance(sel, dict) and len(sel) == 0:
            findings.append({"policy": name, "code": "EMPTY_ENDPOINT_SELECTOR", "severity": "medium", "message": "Empty endpoint_selector applies policy to every workload in namespace."})

        for direction in ("ingress", "egress"):
            for rule in (pol.get(direction) or []):
                if not isinstance(rule, dict):
                    continue
                ents = [str(e).lower() for e in (rule.get("to_entities") or rule.get("from_entities") or [])]
                if "all" in ents:
                    findings.append({"policy": name, "code": "ENTITY_ALL_WILDCARD", "severity": "critical", "message": f"{direction} allows entity 'all'."})
                if "world" in ents and not rule.get("to_ports"):
                    findings.append({"policy": name, "code": "UNRESTRICTED_WORLD", "severity": "high", "message": f"{direction} allows entity 'world' without L4/L7 port restrictions."})

                for cidr in (rule.get("to_cidr") or rule.get("from_cidr") or []):
                    try:
                        net = ipaddress.ip_network(str(cidr), strict=False)
                        if net.prefixlen <= 8:
                            findings.append({"policy": name, "code": "WIDE_CIDR", "severity": "high", "message": f"Overly broad CIDR '{cidr}' in {direction}."})
                    except ValueError:
                        findings.append({"policy": name, "code": "INVALID_CIDR", "severity": "medium", "message": f"Invalid CIDR '{cidr}'."})

                for pblock in (rule.get("to_ports") or []):
                    if not isinstance(pblock, dict):
                        continue
                    for pr in (pblock.get("ports") or []):
                        pstr = str(pr.get("port") or "")
                        if pstr in ("0", "*"):
                            findings.append({"policy": name, "code": "WILDCARD_PORT", "severity": "high", "message": f"Wildcard port '{pstr}' in {direction}."})
                        endp = pr.get("end_port")
                        if isinstance(endp, int) and pstr.isdigit() and (endp - int(pstr)) > 100:
                            findings.append({"policy": name, "code": "WIDE_PORT_RANGE", "severity": "medium", "message": f"Wide port range {pstr}-{endp} in {direction}."})
                    for hrule in ((pblock.get("rules") or {}).get("http") or []):
                        if isinstance(hrule, dict) and str(hrule.get("path") or "") in (".*", "/.*") and not hrule.get("method"):
                            findings.append({"policy": name, "code": "WILDCARD_L7_HTTP", "severity": "medium", "message": "L7 HTTP rule allows all methods and paths."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "policy_count": len(policies),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def _port_matches(rule: dict[str, Any], port: int, proto: str, method: str, path: str) -> bool:
    to_ports = rule.get("to_ports")
    if not to_ports:
        return True
    for pblock in to_ports:
        ports = pblock.get("ports") or []
        port_ok = False
        for pr in ports:
            r_proto = str(pr.get("protocol") or "TCP").upper()
            if r_proto != "ANY" and r_proto != proto:
                continue
            p_raw = str(pr.get("port") or "")
            if p_raw in ("0", "*"):
                port_ok = True
            elif p_raw.isdigit():
                pnum = int(p_raw)
                endp = int(pr.get("end_port", pnum))
                if pnum <= port <= endp:
                    port_ok = True
        if not port_ok:
            continue
        http_rules = (pblock.get("rules") or {}).get("http") or []
        if not http_rules:
            return True
        for hr in http_rules:
            rm = str(hr.get("method") or "").upper()
            rp = str(hr.get("path") or "")
            m_ok = not rm or rm == method
            p_ok = not rp or path.startswith(rp.rstrip("*"))
            if m_ok and p_ok:
                return True
    return False


def simulate_flow_verdict(args: dict[str, Any]) -> dict[str, Any]:
    policies = args.get("policies")
    flow = args.get("flow")
    if not isinstance(policies, list) or not isinstance(flow, dict):
        raise ValueError("'policies' must be a list and 'flow' must be an object.")

    direction = str(flow.get("direction") or "egress").lower()
    src_labels = flow.get("source_labels") or {}
    dst_labels = flow.get("dest_labels") or {}
    dst_entity = str(flow.get("dest_entity") or "").lower()
    dst_ip = str(flow.get("dest_ip") or "")
    port = int(flow.get("port", 443))
    proto = str(flow.get("protocol") or "TCP").upper()
    method = str(flow.get("http_method") or "").upper()
    path = str(flow.get("http_path") or "")

    for pol in policies:
        if not isinstance(pol, dict):
            continue
        if not _labels_match(pol.get("endpoint_selector") or {}, src_labels):
            continue
        for rule in (pol.get(direction) or []):
            if not isinstance(rule, dict):
                continue
            target_ok = False
            ents = [str(e).lower() for e in (rule.get("to_entities") or rule.get("from_entities") or [])]
            if "all" in ents or (dst_entity and dst_entity in ents):
                target_ok = True
            for ep in (rule.get("to_endpoints") or rule.get("from_endpoints") or []):
                if _labels_match(ep, dst_labels):
                    target_ok = True
            for cidr in (rule.get("to_cidr") or rule.get("from_cidr") or []):
                if dst_ip and _cidr_matches(str(cidr), dst_ip):
                    target_ok = True
            if target_ok and _port_matches(rule, port, proto, method, path):
                return {"verdict": "allow", "matched_policy": str(pol.get("name") or "unnamed"), "direction": direction}

    return {"verdict": "deny", "matched_policy": None, "direction": direction}


def audit_syscall_policy(args: dict[str, Any]) -> dict[str, Any]:
    rules = args.get("rules")
    if not isinstance(rules, list):
        raise ValueError("'rules' must be a list of objects.")

    findings: list[dict[str, Any]] = []
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        name = str(rule.get("name") or f"rule-{idx + 1}")
        action = str(rule.get("action") or "audit").lower()
        syscalls = [str(s).strip().lower() for s in (rule.get("syscalls") or [])]
        if "*" in syscalls and action == "allow":
            findings.append({"rule": name, "code": "WILDCARD_SYSCALL_ALLOW", "severity": "critical", "message": "Rule allows all syscalls."})
        risky = sorted(set(syscalls) & HIGH_RISK_SYSCALLS)
        if risky and action == "allow":
            findings.append({"rule": name, "code": "RISKY_SYSCALL_ALLOWED", "severity": "high", "message": f"High-risk syscall(s) allowed: {', '.join(risky)}."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "rule_count": len(rules),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def narrow_policy_from_flows(args: dict[str, Any]) -> dict[str, Any]:
    flows = args.get("flows")
    if not isinstance(flows, list) or not flows:
        raise ValueError("'flows' must be a non-empty list.")
    name = str(args.get("policy_name") or "narrowed-policy")

    grouped: dict[tuple[str, int, str], set[tuple[str, str]]] = {}
    for fl in flows:
        if not isinstance(fl, dict):
            continue
        dst = str(fl.get("dest_ip") or fl.get("dest_entity") or "unknown")
        port = int(fl.get("port", 443))
        proto = str(fl.get("protocol") or "TCP").upper()
        method = str(fl.get("http_method") or "").upper()
        path = str(fl.get("http_path") or "")
        key = (dst, port, proto)
        bucket = grouped.setdefault(key, set())
        if method or path:
            bucket.add((method, path))

    egress = []
    for (dst, port, proto), http_pairs in sorted(grouped.items()):
        pentry: dict[str, Any] = {"ports": [{"port": str(port), "protocol": proto}]}
        if http_pairs:
            pentry["rules"] = {"http": [{"method": m, "path": p} for m, p in sorted(http_pairs)]}
        rule: dict[str, Any] = {"to_ports": [pentry]}
        if "/" in dst or dst.replace(".", "").isdigit():
            rule["to_cidr"] = [dst if "/" in dst else f"{dst}/32"]
        else:
            rule["to_entities"] = [dst]
        egress.append(rule)

    return {"policy": {"name": name, "egress": egress}, "rule_count": len(egress)}


def score_policy_bundle(args: dict[str, Any]) -> dict[str, Any]:
    net = audit_network_policies({"policies": args.get("policies") or []})
    sys_r = audit_syscall_policy({"rules": args.get("syscall_rules") or []})
    pen = {"critical": 30, "high": 15, "medium": 6, "low": 2}
    total_pen = sum(pen.get(f["severity"], 5) for f in net["findings"] + sys_r["findings"])
    score = max(0, 100 - total_pen)
    return {
        "score": score,
        "compliant": net["compliant"] and sys_r["compliant"],
        "network_findings": net["finding_count"],
        "syscall_findings": sys_r["finding_count"],
    }


_HANDLERS = {
    "audit_network_policies": audit_network_policies,
    "simulate_flow_verdict": simulate_flow_verdict,
    "audit_syscall_policy": audit_syscall_policy,
    "narrow_policy_from_flows": narrow_policy_from_flows,
    "score_policy_bundle": score_policy_bundle,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="eBPF/Cilium network and syscall policy linter CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
