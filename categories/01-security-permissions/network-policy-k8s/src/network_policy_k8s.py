"""Pure-stdlib offline Kubernetes NetworkPolicy reachability simulator and auditor."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-network-policy-k8s"
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_network_policies",
        "description": "Audit Kubernetes NetworkPolicy objects for default-allow and selector gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "namespaces": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["policies"],
        },
    },
    {
        "name": "simulate_pod_traffic",
        "description": "Evaluate pod-to-pod reachability under Kubernetes additive NetworkPolicy semantics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "source_pod": {"type": "object"},
                "dest_pod": {"type": "object"},
                "port": {"type": "integer"},
                "protocol": {"type": "string"},
            },
            "required": ["policies", "source_pod", "dest_pod", "port"],
        },
    },
    {
        "name": "check_dns_egress",
        "description": "Verify whether pods governed by egress policies retain UDP/TCP 53 DNS access.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policies": {"type": "array", "items": {"type": "object"}},
                "pods": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["policies", "pods"],
        },
    },
    {
        "name": "generate_default_deny",
        "description": "Generate a namespace default-deny-all Ingress+Egress NetworkPolicy JSON object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["namespace"],
        },
    },
    {
        "name": "suggest_least_privilege_policy",
        "description": "Build a scoped NetworkPolicy permitting traffic from specific source labels to dest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "namespace": {"type": "string"},
                "dest_labels": {"type": "object"},
                "source_labels": {"type": "object"},
                "source_namespace": {"type": "string"},
                "port": {"type": "integer"},
                "protocol": {"type": "string"},
            },
            "required": ["name", "namespace", "dest_labels", "source_labels", "port"],
        },
    },
]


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
        "security_score": max(0, 100 - penalty),
        "severity_counts": counts,
        "findings_count": len(findings),
        "verdict": verdict,
        "findings": findings,
    }


def _match_labels(selector: dict[str, Any] | None, labels: dict[str, str]) -> bool:
    if selector is None:
        return True
    if not isinstance(selector, dict):
        return False
    req = selector.get("matchLabels") if "matchLabels" in selector else selector
    if not req:
        return True
    if not isinstance(req, dict):
        return False
    return all(labels.get(str(k)) == str(v) for k, v in req.items())


def _policy_types(pol: dict[str, Any]) -> set[str]:
    spec = pol.get("spec", {}) if isinstance(pol.get("spec"), dict) else {}
    pt = spec.get("policyTypes")
    if isinstance(pt, list) and pt:
        return {str(x) for x in pt}
    types: set[str] = {"Ingress"}
    if "egress" in spec:
        types.add("Egress")
    return types


def _port_matches(ports: list[dict[str, Any]] | None, port: int, protocol: str) -> bool:
    if not ports:
        return True
    proto = protocol.upper()
    for p in ports:
        if not isinstance(p, dict):
            continue
        p_proto = str(p.get("protocol", "TCP")).upper()
        p_num = p.get("port")
        if p_proto != proto:
            continue
        if p_num is None or int(p_num) == port:
            return True
    return False


def _peer_matches(peer: dict[str, Any], peer_pod: dict[str, Any], local_ns: str) -> bool:
    if not isinstance(peer, dict) or not peer:
        return True
    p_ns = str(peer_pod.get("namespace", local_ns))
    p_labels = {str(k): str(v) for k, v in (peer_pod.get("labels") or {}).items()}
    ns_sel = peer.get("namespaceSelector")
    pod_sel = peer.get("podSelector")
    if ns_sel is not None:
        ns_labels = {str(k): str(v) for k, v in (peer_pod.get("namespace_labels") or {"kubernetes.io/metadata.name": p_ns}).items()}
        if not _match_labels(ns_sel, ns_labels):
            return False
    elif p_ns != local_ns and pod_sel is not None:
        return False
    if pod_sel is not None and not _match_labels(pod_sel, p_labels):
        return False
    if "ipBlock" in peer and ns_sel is None and pod_sel is None:
        return True
    return True


def _eval_direction(
    policies: list[dict[str, Any]],
    subject_pod: dict[str, Any],
    peer_pod: dict[str, Any],
    direction: str,
    port: int,
    protocol: str,
) -> tuple[bool, list[str]]:
    ns = str(subject_pod.get("namespace", "default"))
    labels = {str(k): str(v) for k, v in (subject_pod.get("labels") or {}).items()}
    selecting: list[dict[str, Any]] = []
    for pol in policies:
        if not isinstance(pol, dict):
            continue
        meta = pol.get("metadata", {}) if isinstance(pol.get("metadata"), dict) else {}
        if str(meta.get("namespace", "default")) != ns:
            continue
        if direction not in _policy_types(pol):
            continue
        spec = pol.get("spec", {}) if isinstance(pol.get("spec"), dict) else {}
        if _match_labels(spec.get("podSelector", {}), labels):
            selecting.append(pol)

    if not selecting:
        return True, ["default-allow (no selecting policy)"]

    peer_key = "from" if direction == "Ingress" else "to"
    rules_key = "ingress" if direction == "Ingress" else "egress"
    matched_by: list[str] = []
    for pol in selecting:
        pname = str((pol.get("metadata") or {}).get("name", "unnamed"))
        spec = pol.get("spec", {}) if isinstance(pol.get("spec"), dict) else {}
        rules = spec.get(rules_key) or []
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            if not _port_matches(rule.get("ports"), port, protocol):
                continue
            peers = rule.get(peer_key)
            if not peers or any(_peer_matches(pr, peer_pod, ns) for pr in peers):
                matched_by.append(pname)
                break
    return len(matched_by) > 0, matched_by


def simulate_pod_traffic(
    policies: list[dict[str, Any]],
    source_pod: dict[str, Any],
    dest_pod: dict[str, Any],
    port: int,
    protocol: str = "TCP",
) -> dict[str, Any]:
    """Simulate pod-to-pod connectivity under Kubernetes additive policy semantics."""
    if not isinstance(policies, list):
        raise ValueError("policies must be a list")
    if not isinstance(source_pod, dict) or not isinstance(dest_pod, dict):
        raise ValueError("source_pod and dest_pod must be objects")
    egress_ok, egress_rules = _eval_direction(policies, source_pod, dest_pod, "Egress", int(port), protocol)
    ingress_ok, ingress_rules = _eval_direction(policies, dest_pod, source_pod, "Ingress", int(port), protocol)
    allowed = egress_ok and ingress_ok
    return {
        "allowed": allowed,
        "decision": "allow" if allowed else "deny",
        "port": int(port),
        "protocol": protocol.upper(),
        "source_egress_allowed": egress_ok,
        "source_egress_matched": egress_rules,
        "dest_ingress_allowed": ingress_ok,
        "dest_ingress_matched": ingress_rules,
    }


def check_dns_egress(policies: list[dict[str, Any]], pods: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify pods isolated by egress policies still allow UDP 53 DNS traffic."""
    if not isinstance(policies, list) or not isinstance(pods, list):
        raise ValueError("policies and pods must be lists")
    dns_pod = {"namespace": "kube-system", "labels": {"k8s-app": "kube-dns"}, "namespace_labels": {"kubernetes.io/metadata.name": "kube-system"}}
    broken: list[str] = []
    ok_pods: list[str] = []
    for idx, pod in enumerate(pods):
        if not isinstance(pod, dict):
            continue
        pname = str(pod.get("name", f"pod-{idx + 1}"))
        udp_ok, _ = _eval_direction(policies, pod, dns_pod, "Egress", 53, "UDP")
        tcp_ok, _ = _eval_direction(policies, pod, dns_pod, "Egress", 53, "TCP")
        if udp_ok and tcp_ok:
            ok_pods.append(pname)
        else:
            broken.append(pname)
    return {
        "checked": len(pods),
        "dns_ok_pods": ok_pods,
        "dns_blocked_pods": broken,
        "verdict": "fail" if broken else "pass",
    }


def audit_network_policies(policies: list[dict[str, Any]], namespaces: list[str] | None = None) -> dict[str, Any]:
    """Audit Kubernetes NetworkPolicy manifests for gaps and overly broad rules."""
    if not isinstance(policies, list):
        raise ValueError("policies must be a list")
    findings: list[dict[str, str]] = []
    ns_default_deny: dict[str, set[str]] = {}

    for idx, pol in enumerate(policies):
        if not isinstance(pol, dict):
            continue
        meta = pol.get("metadata", {}) if isinstance(pol.get("metadata"), dict) else {}
        name = str(meta.get("name", f"np-{idx + 1}"))
        ns = str(meta.get("namespace", "default"))
        spec = pol.get("spec", {}) if isinstance(pol.get("spec"), dict) else {}
        pt = _policy_types(pol)
        ns_default_deny.setdefault(ns, set())

        sel = spec.get("podSelector", {})
        is_all_pods = not sel or (isinstance(sel, dict) and not sel.get("matchLabels"))
        if is_all_pods:
            if "Ingress" in pt and not spec.get("ingress"):
                ns_default_deny[ns].add("Ingress")
            if "Egress" in pt and not spec.get("egress"):
                ns_default_deny[ns].add("Egress")

        if "policyTypes" not in spec:
            findings.append({"rule_id": "NP-MISSING-POLICY-TYPES", "severity": "low", "target": f"{ns}/{name}", "message": "NetworkPolicy omits explicit policyTypes field."})

        for rule_key, peer_key in (("ingress", "from"), ("egress", "to")):
            for r in spec.get(rule_key, []) if isinstance(spec.get(rule_key), list) else []:
                if not isinstance(r, dict):
                    continue
                if not r.get(peer_key) and not r.get("ports"):
                    findings.append({"rule_id": "NP-ALLOW-ALL-RULE", "severity": "critical", "target": f"{ns}/{name}", "message": f"Empty {rule_key} rule allows all traffic on all ports."})
                elif any(isinstance(pr, dict) and not pr for pr in (r.get(peer_key) or [])):
                    findings.append({"rule_id": "NP-EMPTY-PEER", "severity": "high", "target": f"{ns}/{name}", "message": f"Empty peer selector in {rule_key} allows all sources/destinations."})

    check_ns = set(namespaces or list(ns_default_deny.keys()))
    for ns in sorted(check_ns):
        covered = ns_default_deny.get(ns, set())
        if "Ingress" not in covered:
            findings.append({"rule_id": "NP-NO-DEFAULT-DENY-INGRESS", "severity": "high", "target": ns, "message": f"Namespace '{ns}' lacks a default-deny Ingress NetworkPolicy."})
        if "Egress" not in covered:
            findings.append({"rule_id": "NP-NO-DEFAULT-DENY-EGRESS", "severity": "medium", "target": ns, "message": f"Namespace '{ns}' lacks a default-deny Egress NetworkPolicy."})

    return _score(findings)


def generate_default_deny(namespace: str, name: str = "default-deny-all") -> dict[str, Any]:
    """Generate a namespace default-deny-all Ingress+Egress NetworkPolicy."""
    if not namespace or not str(namespace).strip():
        raise ValueError("namespace must be a non-empty string")
    np = {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"name": name, "namespace": str(namespace).strip()},
        "spec": {
            "podSelector": {},
            "policyTypes": ["Ingress", "Egress"],
            "ingress": [],
            "egress": [],
        },
    }
    return {"namespace": str(namespace).strip(), "spec": np["spec"], "policy": np}


def suggest_least_privilege_policy(
    name: str,
    namespace: str,
    dest_labels: dict[str, str],
    source_labels: dict[str, str],
    port: int,
    protocol: str = "TCP",
    source_namespace: str | None = None,
) -> dict[str, Any]:
    """Build a scoped ingress NetworkPolicy allowing only specific source pods/ports."""
    peer: dict[str, Any] = {"podSelector": {"matchLabels": dict(source_labels)}}
    if source_namespace:
        peer["namespaceSelector"] = {"matchLabels": {"kubernetes.io/metadata.name": source_namespace}}
    pol = {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"name": name, "namespace": namespace},
        "spec": {
            "podSelector": {"matchLabels": dict(dest_labels)},
            "policyTypes": ["Ingress"],
            "ingress": [{
                "from": [peer],
                "ports": [{"protocol": protocol.upper(), "port": int(port)}],
            }],
        },
    }
    return {"policy": pol}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "audit_network_policies":
            result = audit_network_policies(args["policies"], namespaces=args.get("namespaces"))
        elif tool_name == "simulate_pod_traffic":
            result = simulate_pod_traffic(
                args["policies"],
                args["source_pod"],
                args["dest_pod"],
                int(args["port"]),
                protocol=str(args.get("protocol", "TCP")),
            )
        elif tool_name == "check_dns_egress":
            result = check_dns_egress(args["policies"], args["pods"])
        elif tool_name == "generate_default_deny":
            result = generate_default_deny(args["namespace"], name=str(args.get("name", "default-deny-all")))
        elif tool_name == "suggest_least_privilege_policy":
            result = suggest_least_privilege_policy(
                str(args["name"]),
                str(args["namespace"]),
                args["dest_labels"],
                args["source_labels"],
                int(args["port"]),
                protocol=str(args.get("protocol", "TCP")),
                source_namespace=args.get("source_namespace"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Kubernetes NetworkPolicy simulator")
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
